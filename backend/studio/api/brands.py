"""Marki: tworzenie z kreatora, odczyt, edycja Brand DNA i postęp."""

from fastapi import APIRouter, HTTPException, status
from sqlmodel import Session, select

from studio.api.deps import BrandDep, SessionDep
from studio.catalog.process import PLATFORMS
from studio.models import Brand, ChangeLog, Channel, ProductionItem, Publication, Topic, now
from studio.schemas import BrandIn, NewBrandIn
from studio.services.channels import add_profile
from studio.services.memory import sync_brand_dna
from studio.services.progress import progress_of
from studio.services.social import ProfileError
from studio.services.team import create_starter_team

router = APIRouter(prefix="/api/brands", tags=["brands"])
PLATFORM_NAMES = {option.key: option.name for option in PLATFORMS}


def _view(session: Session, brand: Brand) -> dict:
    competitor = session.exec(
        select(Channel.id).where(Channel.brand_id == brand.id, Channel.role == "competitor")
    ).first()
    chosen = session.exec(
        select(Topic.id).where(Topic.brand_id == brand.id, Topic.status.in_(("saved", "production")))
    ).first()
    approved = session.exec(
        select(ProductionItem.id).where(ProductionItem.brand_id == brand.id, ProductionItem.status == "approved")
    ).first()
    published = session.exec(
        select(Publication.id).where(Publication.brand_id == brand.id, Publication.status == "published")
    ).first()
    return {**brand.model_dump(),
            "progress": progress_of(brand, competitor is not None, chosen is not None, approved is not None,
                                    published is not None)}


@router.get("")
def list_brands(session: SessionDep) -> list[dict]:
    brands = session.exec(select(Brand).order_by(Brand.created_at)).all()
    return [_view(session, brand) for brand in brands]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_brand(data: NewBrandIn, session: SessionDep) -> dict:
    brand = Brand(**data.model_dump(exclude={"accounts"}))
    session.add(brand)
    session.flush()
    create_starter_team(session, brand)
    sync_brand_dna(session, brand)
    for account in data.accounts:
        try:
            add_profile(session, brand, account.platform, account.address, "own")
        except ProfileError as error:
            session.rollback()
            raise HTTPException(422, f"{PLATFORM_NAMES[account.platform]}: {error}") from error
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
