"""Wyszukiwanie konkurencji: kierunek wyszukiwania, uruchomienie, wyniki i pomijanie."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from studio.api.deps import BrandDep, SessionDep, YouTubeDep
from studio.models import DiscoveryCandidate, now
from studio.services import discovery
from studio.services.youtube import YouTubeError

router = APIRouter(prefix="/api/brands/{brand_id}/discovery", tags=["discovery"])


class ProfileIn(BaseModel):
    phrases: list[str] = Field(min_length=1, max_length=discovery.MAX_PHRASES)
    region: str = Field(default="", pattern="^([A-Z]{2})?$")
    language: str = Field(default="", pattern="^([a-z]{2})?$")
    period_days: int = Field(default=30)
    video_format: str = Field(default="any", pattern="^(any|short|long)$")
    min_subscribers: int = Field(default=0, ge=0)
    max_subscribers: int = Field(default=0, ge=0)

    @field_validator("phrases")
    @classmethod
    def _phrases(cls, value: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(phrase.strip() for phrase in value if phrase.strip()))
        if not cleaned:
            raise ValueError("Wpisz co najmniej jedną frazę.")
        if any(len(phrase) > 80 for phrase in cleaned):
            raise ValueError("Fraza może mieć najwyżej 80 znaków.")
        return cleaned

    @field_validator("period_days")
    @classmethod
    def _period(cls, value: int) -> int:
        if value not in (7, 30, 90):
            raise ValueError("Okres to 7, 30 albo 90 dni.")
        return value


def _profile_view(profile) -> dict:
    return {**profile.model_dump(), "estimated_cost": discovery.estimated_cost(len(profile.phrases))}


@router.get("")
def get_profile(brand: BrandDep, session: SessionDep) -> dict:
    return _profile_view(discovery.profile_for(session, brand))


@router.put("")
def save_profile(data: ProfileIn, brand: BrandDep, session: SessionDep) -> dict:
    if data.max_subscribers and data.max_subscribers < data.min_subscribers:
        raise HTTPException(422, "Największa wielkość kanału musi być większa od najmniejszej.")
    profile = discovery.profile_for(session, brand)
    for field, value in data.model_dump().items():
        setattr(profile, field, value)
    profile.updated_at = now()
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return _profile_view(profile)


@router.post("/run")
def run(brand: BrandDep, session: SessionDep, youtube: YouTubeDep) -> list[dict]:
    profile = discovery.profile_for(session, brand)
    if not profile.phrases:
        raise HTTPException(422, "Najpierw zapisz kierunek wyszukiwania z co najmniej jedną frazą.")
    try:
        candidates = [candidate.model_dump() for candidate in discovery.run(session, brand, profile, youtube)]
    except YouTubeError as error:
        raise HTTPException(422, str(error)) from error
    session.commit()
    return candidates


@router.get("/results")
def results(brand: BrandDep, session: SessionDep) -> list[DiscoveryCandidate]:
    return discovery.results(session, brand.id)


@router.post("/dismiss/{external_id}", status_code=204)
def dismiss(external_id: str, brand: BrandDep, session: SessionDep) -> None:
    discovery.dismiss(session, brand.id, external_id)
    session.commit()
