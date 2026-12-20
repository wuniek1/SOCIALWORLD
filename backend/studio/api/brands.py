"""Marki: tworzenie z kreatora, odczyt, edycja Brand DNA i postęp."""

from fastapi import APIRouter, status
from sqlmodel import Session, select

from studio.api.deps import BrandDep, SessionDep
from studio.models import Brand, ChangeLog, Channel, now
from studio.schemas import BrandIn
from studio.services.memory import sync_brand_dna
from studio.services.progress import progress_of
from studio.services.team import create_starter_team

router = APIRouter(prefix="/api/brands", tags=["brands"])


def _view(session: Session, brand: Brand) -> dict:
    own = session.exec(
        select(Channel.id).where(Channel.brand_id == brand.id, Channel.role == "own", Channel.synced_at.is_not(None))
    ).first()
    return {**brand.model_dump(), "progress": progress_of(brand, own is not None)}


@router.get("")
def list_brands(session: SessionDep) -> list[dict]:
    brands = session.exec(select(Brand).order_by(Brand.created_at)).all()
    return [_view(session, brand) for brand in brands]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_brand(data: BrandIn, session: SessionDep) -> dict:
    brand = Brand(**data.model_dump())
    session.add(brand)
    session.flush()
    create_starter_team(session, brand)
    sync_brand_dna(session, brand)
    session.commit()
    session.refresh(brand)
    return _view(session, brand)


@router.get("/{brand_id}")
def get_brand(brand: BrandDep, session: SessionDep) -> dict:
    return _view(session, brand)


@router.put("/{brand_id}")
def update_brand(data: BrandIn, brand: BrandDep, session: SessionDep) -> dict:
    for field, value in data.model_dump().items():
        setattr(brand, field, value)
    brand.updated_at = now()
    session.add(brand)
    sync_brand_dna(session, brand)
    session.add(ChangeLog(brand_id=brand.id, area="brand", summary="Zaktualizowano Brand DNA"))
    session.commit()
    session.refresh(brand)
    return _view(session, brand)


@router.get("/{brand_id}/changes")
def changes(brand: BrandDep, session: SessionDep) -> list[ChangeLog]:
    query = select(ChangeLog).where(ChangeLog.brand_id == brand.id).order_by(ChangeLog.created_at.desc())
    return list(session.exec(query.limit(50)).all())
