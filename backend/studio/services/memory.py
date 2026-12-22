"""Pamięć marki: reguły, przykłady i wnioski, które agenci dostają przy każdej pracy."""

from sqlmodel import Session, col, select

from studio.models import Brand, MemoryEntry

KEPT = ("active", "off")


def _lines(text: str) -> list[str]:
    return [line.strip(" -•\t") for line in text.splitlines() if len(line.strip(" -•\t")) >= 3]


def sync_brand_dna(session: Session, brand: Brand) -> None:
    """Reguły z Brand DNA zastępują poprzednie reguły z tego samego źródła."""
    previous = session.exec(
        select(MemoryEntry).where(MemoryEntry.brand_id == brand.id, MemoryEntry.source == "brand_dna")
    ).all()
    for entry in previous:
        session.delete(entry)
    for line in _lines(brand.voice_do):
        session.add(MemoryEntry(brand_id=brand.id, kind="rule", text=f"Tak: {line}", source="brand_dna"))
    for line in _lines(brand.voice_avoid):
        session.add(MemoryEntry(brand_id=brand.id, kind="rule", text=f"Unikaj: {line}", source="brand_dna"))


def memory_of(session: Session, brand_id: str) -> list[MemoryEntry]:
    """Wpisy przyjęte do pamięci, także wyłączone. Propozycje wniosków czekają w High Tide."""
    query = select(MemoryEntry).where(MemoryEntry.brand_id == brand_id, col(MemoryEntry.status).in_(KEPT))
    return list(session.exec(query.order_by(col(MemoryEntry.created_at).desc())).all())


def decide(session: Session, entry: MemoryEntry, status: str) -> None:
    """Włącza, wyłącza albo odrzuca wpis. Zatwierdzony wniosek wyłącza ten, który zastępuje."""
    if entry.status == "proposed" and status == "active" and entry.replaces:
        outdated = session.get(MemoryEntry, entry.replaces)
        if outdated and outdated.brand_id == entry.brand_id:
            outdated.status = "off"
            session.add(outdated)
    entry.status = status
    session.add(entry)
