"""Pamięć marki: przegląd, ręczne dopisanie i włączanie lub wyłączanie wpisów."""

from fastapi import APIRouter, HTTPException, status

from studio.api.deps import BrandDep, SessionDep
from studio.models import ChangeLog, MemoryEntry
from studio.schemas import MemoryIn, MemoryUpdate
from studio.services.memory import decide, memory_of

router = APIRouter(prefix="/api/brands/{brand_id}/memory", tags=["memory"])


@router.get("")
def list_memory(brand: BrandDep, session: SessionDep) -> list[MemoryEntry]:
    return memory_of(session, brand.id)


@router.post("", status_code=status.HTTP_201_CREATED)
def add_memory(data: MemoryIn, brand: BrandDep, session: SessionDep) -> MemoryEntry:
    entry = MemoryEntry(brand_id=brand.id, kind=data.kind, text=data.text.strip(), reason=data.reason.strip(),
                        source="user")
    session.add(entry)
    session.add(ChangeLog(brand_id=brand.id, area="memory", summary=f"Dodano do pamięci: {entry.text[:60]}"))
    session.commit()
    session.refresh(entry)
    return entry


@router.patch("/{entry_id}")
def update_memory(entry_id: int, data: MemoryUpdate, brand: BrandDep, session: SessionDep) -> MemoryEntry:
    entry = session.get(MemoryEntry, entry_id)
    if entry is None or entry.brand_id != brand.id:
        raise HTTPException(404, "Nie znaleziono wpisu.")
    decide(session, entry, data.status)
    session.commit()
    session.refresh(entry)
    return entry


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_memory(entry_id: int, brand: BrandDep, session: SessionDep) -> None:
    entry = session.get(MemoryEntry, entry_id)
    if entry is None or entry.brand_id != brand.id:
        raise HTTPException(404, "Nie znaleziono wpisu.")
    session.delete(entry)
    session.commit()
