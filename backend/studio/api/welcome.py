"""Ekran powitalny: imię osoby i to, co czeka na nią we wszystkich markach."""

from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from studio.api.deps import SessionDep
from studio.models import Brand, ProductionItem, Profile, Publication
from studio.services.branding import emblem
from studio.services.overview import brand_overview, week_start
from studio.services.publishing import place

router = APIRouter(prefix="/api", tags=["welcome"])
LIMIT = 6


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)


def _profile(session: Session) -> Profile:
    return session.get(Profile, 1) or Profile()


@router.get("/profile")
def read_profile(session: SessionDep) -> dict:
    return {"name": _profile(session).name}


@router.put("/profile")
def save_profile(data: ProfileIn, session: SessionDep) -> dict:
    profile = _profile(session)
    profile.name = data.name.strip()
    session.add(profile)
    session.commit()
    return {"name": profile.name}


@router.get("/welcome")
def welcome(session: SessionDep, request: Request) -> dict:
    """Decyzje i najbliższe publikacje ze wszystkich marek oraz stan fali każdej marki."""
    moment = datetime.now().astimezone()
    brands, waiting = [], []
    for brand in session.exec(select(Brand).order_by(Brand.created_at)).all():
        data = brand_overview(session, brand, week_start(moment.date()), moment)
        mark = {"brand_id": brand.id, "brand": brand.name}
        brands.append({"id": brand.id, "name": brand.name, "niche": brand.niche, "color": brand.colors.get("primary", ""),
                       "logo": emblem(request.app.state.settings.data_dir, brand.id),
                       "wave": [{"name": step["name"], "state": step["state"]} for step in data["wave"]],
                       "waiting": len(data["waiting"]), "running": len(data["running"])})
        waiting += [{**mark, **entry} for entry in data["waiting"]]
    upcoming = session.exec(
        select(Publication, ProductionItem.title, Brand.name)
        .join(ProductionItem, ProductionItem.id == Publication.item_id).join(Brand, Brand.id == Publication.brand_id)
        .where(Publication.status == "planned", Publication.scheduled_at >= moment)
        .order_by(Publication.scheduled_at).limit(LIMIT)
    ).all()
    upcoming = [{"brand_id": p.brand_id, "brand": brand, "title": title, "place": place(session, p),
                 "start": p.scheduled_at, "link": f"/marka/{p.brand_id}/przyplyw"} for p, title, brand in upcoming]
    return {"name": _profile(session).name, "brands": brands, "waiting": waiting[:LIMIT], "upcoming": upcoming[:LIMIT]}
