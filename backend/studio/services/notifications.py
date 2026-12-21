"""Powiadomienia o pracy w tle. Ekran pyta o nowe co kilka sekund i pokazuje je w okienku i pod dzwonkiem."""

from sqlmodel import Session, col, select

from studio.models import Brand, Notification

KEEP = 100


def notify(session: Session, brand_id: str, kind: str, title: str, body: str = "", link: str = "",
           tone: str = "ok") -> None:
    session.add(Notification(brand_id=brand_id, kind=kind, tone=tone, title=title, body=body, link=link))


def recent(session: Session, after: int = 0, limit: int = 30) -> dict:
    query = select(Notification, Brand.name).join(Brand).order_by(col(Notification.id).desc()).limit(limit)
    if after:
        query = query.where(Notification.id > after)
    items = [{**note.model_dump(), "brand": name} for note, name in session.exec(query).all()]
    unread = len(session.exec(select(Notification.id).where(col(Notification.read).is_(False))).all())
    return {"items": items, "unread": unread}


def mark_read(session: Session) -> None:
    for note in session.exec(select(Notification).where(col(Notification.read).is_(False))).all():
        note.read = True
        session.add(note)
    old = session.exec(select(Notification).order_by(col(Notification.id).desc()).offset(KEEP)).all()
    for note in old:
        session.delete(note)


def remove(session: Session, notification_id: int | None = None) -> None:
    """Usuwa jedno powiadomienie albo wszystkie."""
    query = select(Notification)
    if notification_id is not None:
        query = query.where(Notification.id == notification_id)
    for note in session.exec(query).all():
        session.delete(note)
