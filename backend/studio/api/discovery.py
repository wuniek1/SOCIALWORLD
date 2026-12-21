"""Wyszukiwarka konkurencji dla wszystkich serwisów: kierunek, uruchomienie, wyniki, pomijanie."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from studio.api.deps import BrandDep, SecretBoxDep, SessionDep, connected_secret
from studio.models import CompetitorCandidate, now
from studio.services import costs, discovery, llm, usage
from studio.services.youtube import YouTubeClient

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
            raise ValueError("Wpisz, czego szukasz.")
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
    return {**profile.model_dump(), "youtube_cost": discovery.youtube_cost(len(profile.phrases))}


@router.get("")
def get_profile(brand: BrandDep, session: SessionDep) -> dict:
    return _profile_view(discovery.profile_for(session, brand))


@router.put("")
def save_profile(data: ProfileIn, brand: BrandDep, session: SessionDep) -> dict:
    if data.max_subscribers and data.max_subscribers < data.min_subscribers:
        raise HTTPException(422, "Największa wielkość konta musi być większa od najmniejszej.")
    profile = discovery.profile_for(session, brand)
    for field, value in data.model_dump().items():
        setattr(profile, field, value)
    profile.updated_at = now()
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return _profile_view(profile)


@router.post("/run")
def run(brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep) -> dict:
    youtube_key = connected_secret(session, box, "youtube")
    web = llm.missing(session, box, brand.id, ["trend_analyst"]) is None
    if not youtube_key and not web:
        raise HTTPException(409, "Podłącz w Integracjach Claude albo YouTube, żeby wyszukiwać konkurencję.")
    costs.ensure_budget(session, brand.id)
    profile = discovery.profile_for(session, brand)
    with request.app.state.http() as http:
        youtube = YouTubeClient(youtube_key, http) if youtube_key else None
        brain = llm.brain_for(session, box, http, brand.id, "trend_analyst")[0] if web else None
        result = discovery.run(session, brand, profile, youtube, brain)
        usage.record_clients(session, brand.id, "discovery", youtube=youtube)
        response = {"candidates": [c.model_dump() for c in result.candidates], "notes": result.notes}
    session.commit()
    return response


@router.get("/results")
def results(brand: BrandDep, session: SessionDep) -> list[CompetitorCandidate]:
    return discovery.results(session, brand.id)


@router.delete("/results", status_code=204)
def clear_results(brand: BrandDep, session: SessionDep) -> None:
    discovery.clear_results(session, brand.id)
    session.commit()


@router.post("/dismiss/{platform}/{external_id}", status_code=204)
def dismiss(platform: str, external_id: str, brand: BrandDep, session: SessionDep) -> None:
    discovery.dismiss(session, brand.id, platform, external_id)
    session.commit()
