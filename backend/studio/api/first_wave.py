"""First Wave: przygotowanie nowej marki z pomocą Załogi, od pomysłu do gotowej marki."""

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field, field_validator

from studio.api.deps import SessionDep
from studio.catalog.fonts import FONTS, font_file
from studio.catalog.layouts import LAYOUTS
from studio.models import Brand, BrandDraft
from studio.services import first_wave, graphics
from studio.services.first_wave import Brief, Choice, Crew
from studio.services.jobs import JobError

router = APIRouter(prefix="/api/first-wave", tags=["first-wave"])
MAX_CHOICE = 20_000  # znaków


class ChoiceIn(BaseModel):
    """Wybór w trakcie pracy: może być niepełny, sprawdzamy go dopiero przy zleceniu Załogi i tworzeniu marki."""

    choice: dict

    @field_validator("choice")
    @classmethod
    def _size(cls, value: dict) -> dict:
        if len(json.dumps(value, ensure_ascii=False)) > MAX_CHOICE:
            raise ValueError("Opis marki jest za długi.")
        return value


class CreateIn(BaseModel):
    choice: Choice
    crew: Crew = Field(default_factory=Crew)


def get_draft(draft_id: str, session: SessionDep) -> BrandDraft:
    draft = session.get(BrandDraft, draft_id)
    if draft is None or draft.status not in first_wave.OPEN:
        raise HTTPException(404, "Nie ma już tego szkicu marki.")
    return first_wave.current(session, draft)


DraftDep = Annotated[BrandDraft, Depends(get_draft)]
Hex = Annotated[str, Query(pattern="^#[0-9a-fA-F]{6}$")]


def _begin(request: Request, session: SessionDep, draft: BrandDraft, stage: str) -> dict:
    try:
        return first_wave.view(session, first_wave.begin(request.app.state.jobs, session, draft, stage))
    except JobError as error:
        raise HTTPException(409, str(error)) from error


@router.get("")
def drafts(session: SessionDep) -> list[dict]:
    """Rozpoczęte marki, do których można wrócić."""
    return [{"id": draft.id, "status": draft.status, "updated_at": draft.updated_at,
             "title": draft.choice.get("brand", {}).get("name") or draft.brief.get("name") or draft.brief["idea"]}
            for draft in first_wave.open_drafts(session)]


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def start(brief: Brief, session: SessionDep, request: Request) -> dict:
    return _begin(request, session, BrandDraft(brief=brief.model_dump()), "directions")


@router.get("/preview")
def preview(primary: Hex, secondary: Hex, accent: Hex, font: str, layout: str,
            headline: Annotated[str, Query(max_length=90)] = "") -> Response:
    """Przykładowa grafika w stylu marki, której jeszcze nie ma. Bez kosztów."""
    if font not in FONTS or layout not in LAYOUTS:
        raise HTTPException(422, "Wybierz font i układ z listy.")
    brand = Brand(name="", niche="", colors={"primary": primary, "secondary": secondary, "accent": accent})
    image = graphics.style_preview(brand, {"heading": font_file(font, "heading")}, layout, headline or "Aa")
    return Response(image, media_type="image/png", headers={"Cache-Control": "max-age=3600"})


@router.get("/{draft_id}")
def get(draft: DraftDep, session: SessionDep) -> dict:
    return first_wave.view(session, draft)


@router.put("/{draft_id}/choice")
def keep_choice(data: ChoiceIn, draft: DraftDep, session: SessionDep) -> dict:
    first_wave.keep_choice(session, draft, data.choice)
    return first_wave.view(session, draft)


@router.post("/{draft_id}/directions", status_code=status.HTTP_202_ACCEPTED)
def directions(brief: Brief, draft: DraftDep, session: SessionDep, request: Request) -> dict:
    """Nowe kierunki: te same odpowiedzi korzystają z gotowego researchu, zmienione robią go od nowa."""
    if brief.model_dump() != draft.brief:
        draft.brief, draft.research = brief.model_dump(), ""
    return _begin(request, session, draft, "directions")


@router.post("/{draft_id}/names", status_code=status.HTTP_202_ACCEPTED)
def names(draft: DraftDep, session: SessionDep, request: Request) -> dict:
    return _begin(request, session, draft, "names")


@router.post("/{draft_id}/crew", status_code=status.HTTP_202_ACCEPTED)
def crew(choice: Choice, draft: DraftDep, session: SessionDep, request: Request) -> dict:
    draft.choice = {**draft.choice, **choice.model_dump()}  # ekran trzyma tu też swój krok
    return _begin(request, session, draft, "crew")


@router.post("/{draft_id}/create", status_code=status.HTTP_201_CREATED)
def create(data: CreateIn, draft: DraftDep, session: SessionDep, request: Request) -> dict:
    try:
        brand = first_wave.create_brand(session, request.app.state.settings.data_dir, draft, data.choice, data.crew)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    return {"brand_id": brand.id}


@router.delete("/{draft_id}", status_code=status.HTTP_204_NO_CONTENT)
def discard(draft: DraftDep, session: SessionDep) -> None:
    try:
        first_wave.discard(session, draft)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
