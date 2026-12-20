"""Pamięć marki: reguły, przykłady i wnioski, które agenci dostają przy każdej pracy."""

from sqlmodel import Session, select

from studio.models import Brand, MemoryEntry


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
    query = select(MemoryEntry).where(MemoryEntry.brand_id == brand_id).order_by(MemoryEntry.created_at.desc())
    return list(session.exec(query).all())
