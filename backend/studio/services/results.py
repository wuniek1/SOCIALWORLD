"""Wyniki publikacji: skąd pochodzą, jak wypadają na tle konta i co z nich wiedzą następne materiały.

Porównanie ma sens dopiero, gdy post zdążył zebrać wyniki, a konto albo serwis ma do czego go przyrównać. Dlatego
świeże publikacje i te bez punktu odniesienia nie trafiają do poleceń dla agentów.
"""

from datetime import datetime, timedelta
from statistics import median

from sqlmodel import Session, col, select

from studio.catalog.process import OTHER_PLATFORM, PLATFORM_NAMES
from studio.models import Channel, ProductionItem, Publication, Video, now
from studio.services import channels
from studio.services.jobs import aware

RIPE_AFTER = timedelta(days=3)  # wcześniej post dopiero zbiera wyniki
FORGET_AFTER = timedelta(days=30)  # o brakujące wyniki starszych publikacji już nie prosimy
ENOUGH_TO_COMPARE = 4  # tyle innych publikacji w serwisie, gdy konto nie ma własnej mediany
SMALL_SAMPLE = 6
GOOD, WEAK = 1.2, 0.8  # wynik względem mediany, od którego materiał uznajemy za mocny albo słaby


def place(session: Session, publication: Publication) -> str:
    """Gdzie idzie materiał: serwis, a gdy wybrano konto, także jego nazwa."""
    account = session.get(Channel, publication.channel_id) if publication.channel_id else None
    name = PLATFORM_NAMES.get(publication.platform, publication.platform)
    if account is None:
        return name
    return account.title if account.platform == OTHER_PLATFORM else f"{name}, {account.title or account.handle}"


def _published(session: Session, brand_id: str) -> list[Publication]:
    return list(session.exec(select(Publication).where(Publication.brand_id == brand_id,
                                                       Publication.status == "published")
                             .order_by(col(Publication.scheduled_at))).all())


def _matched(session: Session, publication: Publication) -> tuple[Channel, Video] | None:
    """Post z danych konta marki (Analiza → odświeżanie kont), którego adres pasuje do wklejonego."""
    url = publication.post_url.rstrip("/")
    if not url:
        return None
    accounts = [c for c in channels.channels_of(session, publication.brand_id, publication.platform)
                if c.role == "own"]
    for account in accounts:
        for row in session.exec(select(Video).where(Video.channel_id == account.id)).all():
            if (row.url and row.url.rstrip("/") == url) or (row.external_id and row.external_id in url):
                return account, row
    return None


def results(session: Session, brand_id: str) -> list[dict]:
    """Opublikowane materiały z wynikami: z danych konta (z porównaniem do mediany konta), z Zernio albo wpisane ręcznie."""
    rows = []
    for publication in _published(session, brand_id):
        item = session.get(ProductionItem, publication.item_id)
        match = _matched(session, publication)
        stats = None
        if match:
            account, post = match
            stats = next((row for row in channels.video_rows(session, account) if row["id"] == post.external_id), None)
        metrics = {key: stats[key] for key in ("views", "likes", "comments", "shares")} if stats else \
            dict(publication.metrics)
        source = "account" if stats else "zernio" if publication.metrics_at and publication.metrics else "manual"
        rows.append({
            "id": publication.id, "item_id": item.id, "title": item.title, "format": item.format,
            "platform": publication.platform, "place": place(session, publication), "post_url": publication.post_url,
            "published_at": publication.published_at, "source": source,
            "metrics": metrics, "vs_median": stats["vs_median"] if stats else None,
            "engagement": stats["engagement"] if stats else None, "hook": item.content.get("hook", ""),
        })
    return rows


def _reach(metrics: dict) -> int:
    return metrics.get("views") or (metrics.get("likes") or 0) + (metrics.get("comments") or 0)


def ripe_at(row: dict) -> datetime:
    return aware(row["published_at"]) + RIPE_AFTER


def measured(session: Session, brand_id: str) -> list[dict]:
    """Publikacje, które mają wyniki: czy już dojrzały, ile razy lepiej wypadły od zwykłego posta i jaki miały pomysł."""
    rows = [row for row in results(session, brand_id) if _reach(row["metrics"])]
    measured_rows = []
    for row in rows:
        others = [_reach(other["metrics"]) for other in rows
                  if other["platform"] == row["platform"] and other["id"] != row["id"]]
        ratio = row["vs_median"]
        if ratio is None and len(others) >= ENOUGH_TO_COMPARE and median(others):
            ratio = round(_reach(row["metrics"]) / median(others), 2)
        measured_rows.append({**row, "ratio": ratio, "ripe": ripe_at(row) <= now(),
                              "direction": session.get(ProductionItem, row["item_id"]).direction or {}})
    return measured_rows


def missing(session: Session, brand_id: str, moment: datetime) -> int:
    """Ile niedawnych publikacji nie ma żadnych wyników, choć powinny już być."""
    return sum(1 for publication in _published(session, brand_id)
               if not publication.metrics and publication.published_at
               and RIPE_AFTER <= moment - aware(publication.published_at) <= FORGET_AFTER
               and _matched(session, publication) is None)


def facts(session: Session, brand_id: str) -> str:
    """Najmocniejsze i najsłabsze materiały marki jako tekst do promptu. Pusty, dopóki nie ma czego porównać."""
    rows = sorted((row for row in measured(session, brand_id) if row["ripe"] and row["ratio"] is not None),
                  key=lambda row: row["ratio"], reverse=True)
    best = [row for row in rows if row["ratio"] >= GOOD][:3]
    weak = [row for row in rows if row["ratio"] <= WEAK][-2:]
    if len(rows) < 2 or not (best or weak):
        return ""
    lines = ["Prawdziwe wyniki poprzednich materiałów marki (1,0× to jej zwykły post):"]
    lines += [f"- zadziałało: {_line(row)}" for row in best] + [f"- przeszło bez echa: {_line(row)}" for row in weak]
    lines.append("Przenieś to, co mogło zadziałać (obietnica, napięcie, konkret, forma), a nie temat, zdanie ani wygląd.")
    if len(rows) < SMALL_SAMPLE:
        lines.append(f"To tylko {len(rows)} publikacji, więc traktuj je jako ślad, nie jako regułę.")
    return "\n".join(lines)


def _line(row: dict) -> str:
    skeleton = row["direction"].get("skeleton")
    return (f"„{row['title']}” ({row['format']}, {row['place']}), {str(row['ratio']).replace('.', ',')}×, "
            f"hak: „{row['hook']}”" + (f", budowa: {skeleton}" if skeleton else ""))
