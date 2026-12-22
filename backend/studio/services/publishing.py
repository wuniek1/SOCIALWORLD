"""Publikacja: kalendarz gotowych materiałów, pakiet do publikacji i wpisywanie wyników (ich odczyt: results.py).

Na połączone konto Studio wysyła materiał samo, po Twojej zgodzie (delivery.py). Na pozostałe publikujesz sam: Studio
przypomina o terminie, daje pakiet (pliki i opis) i po wklejeniu adresu posta łączy go z danymi konta z Analizy.
"""

import io
import zipfile
from datetime import datetime
from pathlib import Path

from sqlmodel import Session, col, select

from studio.catalog.process import OTHER_PLATFORM, PLATFORM_NAMES
from studio.models import Channel, ProductionItem, Publication, now
from studio.services import channels, graphics, notifications, video
from studio.services.jobs import JobContext, aware
from studio.services.results import place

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
