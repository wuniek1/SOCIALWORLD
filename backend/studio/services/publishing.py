"""Publikacja: kalendarz gotowych materiałów, pakiet do publikacji i wyniki po publikacji.

Na połączone konto Studio wysyła materiał samo, po Twojej zgodzie (delivery.py). Na pozostałe publikujesz sam: Studio
przypomina o terminie, daje pakiet (pliki i opis) i po wklejeniu adresu posta łączy go z danymi konta z Analizy.
"""

import io
import zipfile
from datetime import datetime
from pathlib import Path

from pydantic import Field
from sqlmodel import Session, col, select

from studio.catalog.process import OTHER_PLATFORM, PLATFORM_NAMES
from studio.models import Brand, Channel, ProductionItem, Publication, Video, now
from studio.services import channels, costs, graphics, notifications, usage, video
from studio.services.ai import StructuredError, Tolerant, tool_schema
from studio.services.jobs import JobContext, aware
from studio.services.llm import Brain
from studio.services.prompts import system_prompt

IN_DELIVERY = ("sending", "waiting")  # materiał jest wysyłany albo czeka na termin w Zernio
AI_LABEL = ("Materiał powstał z pomocą AI: jeśli serwis ma oznaczenie treści wygenerowanej przez AI "
            "albo współpracy reklamowej, włącz je przy publikacji.")


class PublishingError(ValueError):
    """Komunikat dla użytkownika."""


def publications_of(session: Session, brand_id: str) -> list[Publication]:
    return list(session.exec(select(Publication).where(Publication.brand_id == brand_id)
                             .order_by(col(Publication.scheduled_at))).all())


def own_accounts(session: Session, brand_id: str, platform: str) -> list[Channel]:
    return [c for c in channels.channels_of(session, brand_id, platform) if c.role == "own"]


def place(session: Session, publication: Publication) -> str:
    """Gdzie idzie materiał: serwis, a gdy wybrano konto, także jego nazwa."""
    account = session.get(Channel, publication.channel_id) if publication.channel_id else None
    name = PLATFORM_NAMES.get(publication.platform, publication.platform)
    if account is None:
        return name
    return account.title if account.platform == OTHER_PLATFORM else f"{name}, {account.title or account.handle}"


def schedule(session: Session, brand_id: str, item: ProductionItem, platform: str, scheduled_at: datetime,
             channel_id: int | None) -> Publication:
    if item.brand_id != brand_id or item.status != "approved":
        raise PublishingError("Zaplanować można tylko zatwierdzony materiał.")
    if platform not in PLATFORM_NAMES:
        raise PublishingError("Nieznany serwis.")
    if channel_id is not None and channel_id not in {c.id for c in own_accounts(session, brand_id, platform)}:
        raise PublishingError("To nie jest Twoje konto w tym serwisie.")
    if platform == OTHER_PLATFORM and channel_id is None:
        raise PublishingError("Wybierz konto, na które idzie materiał.")
    publication = Publication(brand_id=brand_id, item_id=item.id, platform=platform, channel_id=channel_id,
                              scheduled_at=scheduled_at)
    session.add(publication)
    session.commit()
    session.refresh(publication)
    return publication


def ensure_not_sent(publication: Publication) -> None:
    if publication.delivery in IN_DELIVERY:
        raise PublishingError("Ten materiał jest już zlecony do publikacji. Najpierw wycofaj go w High Tide.")


def reschedule(session: Session, publication: Publication, scheduled_at: datetime) -> None:
    ensure_not_sent(publication)
    publication.scheduled_at, publication.reminded = scheduled_at, False
    session.add(publication)
    session.commit()


def mark_published(session: Session, publication: Publication, post_url: str) -> None:
    ensure_not_sent(publication)
    publication.status, publication.delivery, publication.post_url = "published", "", post_url.strip()
    publication.published_at = publication.published_at or now()
    session.add(publication)
    session.commit()


def save_metrics(session: Session, publication: Publication, metrics: dict) -> None:
    publication.metrics = {key: value for key, value in metrics.items() if value is not None}
    session.add(publication)
    session.commit()


# --- przypomnienia ------------------------------------------------------------------------------------------


def check_due(context: JobContext, moment: datetime) -> None:
    """Powiadomienie, gdy minie termin zaplanowanej publikacji (raz na publikację)."""
    with Session(context.engine) as session:
        due = session.exec(select(Publication).where(Publication.status == "planned",
                                                     Publication.reminded == False,  # noqa: E712
                                                     col(Publication.delivery).not_in(IN_DELIVERY))).all()
        for publication in due:
            if aware(publication.scheduled_at) > moment:
                continue
            item = session.get(ProductionItem, publication.item_id)
            notifications.notify(session, publication.brand_id, "publishing",
                                 f"Czas na publikację: {item.title}",
                                 f"{place(session, publication)}: pobierz pakiet "
                                 "i opublikuj, a potem wklej adres posta.",
                                 f"/marka/{publication.brand_id}/publikacja")
            publication.reminded = True
            session.add(publication)
        session.commit()


# --- pakiet do publikacji -----------------------------------------------------------------------------------


def caption_text(item: ProductionItem) -> str:
    content = item.content
    parts = [content.get("caption", ""), content.get("cta", ""), " ".join(content.get("hashtags", []))]
    return "\n\n".join(part for part in parts if part)


def package(data_dir: Path, session: Session, item: ProductionItem) -> bytes:
    """ZIP do ręcznej publikacji: gotowa rolka, grafiki, animacje i opis z CTA i hashtagami."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("opis.txt", f"{caption_text(item)}\n\n---\n{AI_LABEL}\n")
        current = video.video_of(session, item.id)
        if current and current.video_file:
            path = video.folder(data_dir, item) / current.video_file
            if path.is_file():
                archive.write(path, "rolka.mp4", compress_type=zipfile.ZIP_STORED)
        base = graphics.folder(data_dir, item)
        for image in graphics.images_of(session, item.id):
            for name, target in ((image.image, f"grafika-{image.index + 1}.png"),
                                 (image.motion, f"animacja-{image.index + 1}.mp4")):
                if name and (base / name).is_file():
                    archive.write(base / name, target, compress_type=zipfile.ZIP_STORED)
    return buffer.getvalue()


# --- wyniki -------------------------------------------------------------------------------------------------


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
    for publication in publications_of(session, brand_id):
        if publication.status != "published":
            continue
        item = session.get(ProductionItem, publication.item_id)
        match = _matched(session, publication)
        stats = None
        if match:
            account, post = match
            stats = next((row for row in channels.video_rows(session, account) if row["id"] == post.external_id), None)
        metrics = {key: stats[key] for key in ("views", "likes", "comments", "shares")} if stats else \
            dict(publication.metrics)
        rows.append({
            "id": publication.id, "item_id": item.id, "title": item.title, "format": item.format,
            "platform": publication.platform, "place": place(session, publication), "post_url": publication.post_url,
            "published_at": publication.published_at, "source": "account" if stats else "zernio" if publication.metrics_at and publication.metrics else "manual",
            "metrics": metrics, "vs_median": stats["vs_median"] if stats else None,
            "engagement": stats["engagement"] if stats else None, "hook": item.content.get("hook", ""),
        })
    return rows


class Insight(Tolerant):
    text: str = Field(min_length=10, max_length=300)


class InsightsForm(Tolerant):
    insights: list[Insight] = Field(default_factory=list, max_length=6)


INSIGHTS_SCHEMA = tool_schema(InsightsForm)


def insights(session: Session, brand: Brand, analyst: Brain) -> list[str]:
    """Analityk wyników czyta opublikowane materiały i ich wyniki i wypisuje wnioski do pamięci marki."""
    data = results(session, brand.id)
    if len(data) < 2:
        raise PublishingError("Wnioski mają sens od 2 opublikowanych materiałów z wynikami.")
    costs.ensure_budget(session, brand.id)
    lines = [f"- {row['title']} ({row['format']}, {row['place']}): "
             f"hak „{row['hook']}”; wyniki {row['metrics']}; względem mediany konta {row['vs_median'] or 'brak'}"
             for row in data]
    prompt = ("Przeanalizuj wyniki opublikowanych materiałów marki i wypisz 3–5 konkretnych wniosków dla zespołu "
              "(co działa, czego unikać: formaty, haki, tematy, serwisy). Każdy wniosek jednym zdaniem po polsku, "
              "z odniesieniem do liczb. Bez wniosków z jednego przypadku podanych jako reguła.\n\n" + "\n".join(lines))
    try:
        form, completion = analyst.structured(system_prompt(session, brand, "performance_analyst"), prompt,
                                              "zapisz_wnioski", "Zapisuje wnioski z wyników publikacji.",
                                              INSIGHTS_SCHEMA, InsightsForm.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, "performance_analyst", "publishing_insights", error.completion)
        raise
    usage.record(session, brand.id, "performance_analyst", "publishing_insights", completion)
    return [insight.text for insight in form.insights]


def view(session: Session, publication: Publication) -> dict:
    item = session.get(ProductionItem, publication.item_id)
    overdue = (publication.status == "planned" and publication.delivery not in IN_DELIVERY
               and aware(publication.scheduled_at) <= now())
    shown = publication.model_dump(exclude={"delivery_options", "remote_key", "remote_id"})
    return {**shown, "title": item.title, "format": item.format, "overdue": overdue,
            "place": place(session, publication), "delivery_when": (publication.delivery_options or {}).get("when"),
            "caption": caption_text(item)}


def in_delivery(session: Session, item: ProductionItem) -> bool:
    return session.exec(select(Publication.id).where(Publication.item_id == item.id,
                                                     col(Publication.delivery).in_(IN_DELIVERY))).first() is not None


def remove_all(session: Session, item: ProductionItem) -> None:
    for publication in session.exec(select(Publication).where(Publication.item_id == item.id)).all():
        session.delete(publication)
