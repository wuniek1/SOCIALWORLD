"""Marki: tworzenie z kreatora, odczyt, edycja Brand DNA i postęp."""

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session, select

from studio.api.deps import BrandDep, SessionDep
from studio.catalog.process import PLATFORM_NAMES
from studio.models import Brand, ChangeLog, now
from studio.schemas import BrandIn, NewBrandIn
from studio.services.branding import emblem
from studio.services.channels import add_profile
from studio.services.memory import sync_brand_dna
from studio.services.progress import brand_progress
from studio.services.social import ProfileError
from studio.services.team import create_starter_team

router = APIRouter(prefix="/api/brands", tags=["brands"])


def _view(request: Request, session: Session, brand: Brand) -> dict:
    return {**brand.model_dump(), "progress": brand_progress(session, brand),
            "logo": emblem(request.app.state.settings.data_dir, brand.id)}


@router.get("")
def list_brands(session: SessionDep, request: Request) -> list[dict]:
    brands = session.exec(select(Brand).order_by(Brand.created_at)).all()
    return [_view(request, session, brand) for brand in brands]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_brand(data: NewBrandIn, session: SessionDep, request: Request) -> dict:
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
    return _view(request, session, brand)


@router.get("/{brand_id}")
def get_brand(brand: BrandDep, session: SessionDep, request: Request) -> dict:
    return _view(request, session, brand)


@router.put("/{brand_id}")
def update_brand(data: BrandIn, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    for field, value in data.model_dump().items():
        setattr(brand, field, value)
    brand.updated_at = now()
    session.add(brand)
    sync_brand_dna(session, brand)
    session.add(ChangeLog(brand_id=brand.id, area="brand", summary="Zaktualizowano Brand DNA"))
    session.commit()
    session.refresh(brand)
    return _view(request, session, brand)
