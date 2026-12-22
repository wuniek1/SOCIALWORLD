"""Nowa marka z gotowych materiałów: brand guide, logo, fonty i opisy."""

import io
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, field_validator

from studio.api.deps import SessionDep
from studio.models import BrandGuide
from studio.services import brand_guide, guide_pages
from studio.services.brand_guide import GuideChoice
from studio.services.guide_intake import MaterialError
from studio.services.jobs import JobError

router = APIRouter(prefix="/api/brand-guides", tags=["brand-guide"])
MAX_CHOICE = 60_000  # znaków


class ChoiceIn(BaseModel):
    """Wybór w trakcie sprawdzania: może być niepełny, pilnujemy go dopiero przy tworzeniu marki."""

    choice: dict

    @field_validator("choice")
    @classmethod
    def _size(cls, value: dict) -> dict:
        if len(json.dumps(value, ensure_ascii=False)) > MAX_CHOICE:
            raise ValueError("Opis marki jest za długi.")
        return value


def get_guide(guide_id: str, session: SessionDep) -> BrandGuide:
    guide = session.get(BrandGuide, guide_id)
    if guide is None or guide.status not in brand_guide.OPEN:
        raise HTTPException(404, "Nie ma już tych materiałów.")
    return brand_guide.current(session, guide)


GuideDep = Annotated[BrandGuide, Depends(get_guide)]


def _view(request: Request, session: SessionDep, guide: BrandGuide) -> dict:
    return brand_guide.view(session, request.app.state.settings.data_dir, guide)


@router.get("")
def guides(session: SessionDep) -> list[dict]:
    """Materiały, do których można wrócić."""
    return [{"id": guide.id, "status": guide.status, "updated_at": guide.updated_at, "title": brand_guide.title(guide)}
            for guide in brand_guide.open_guides(session)]


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def receive(files: list[UploadFile], session: SessionDep, request: Request) -> dict:
    try:
        guide = brand_guide.receive(request.app.state.jobs, session, [(file.filename or "", file.file) for file in files])
    except MaterialError as error:
        raise HTTPException(422, str(error)) from error
    return _view(request, session, guide)


@router.get("/{guide_id}")
def get(guide: GuideDep, session: SessionDep, request: Request) -> dict:
    return _view(request, session, guide)


@router.post("/{guide_id}/read", status_code=status.HTTP_202_ACCEPTED)
def read(guide: GuideDep, session: SessionDep, request: Request) -> dict:
    try:
        return _view(request, session, brand_guide.begin_read(request.app.state.jobs, session, guide))
    except JobError as error:
        raise HTTPException(409, str(error)) from error


@router.put("/{guide_id}/choice", status_code=status.HTTP_204_NO_CONTENT)
def keep_choice(data: ChoiceIn, guide: GuideDep, session: SessionDep) -> None:
    brand_guide.keep_choice(session, guide, data.choice)


@router.get("/{guide_id}/files/{number}/{page}")
def source_page(number: int, page: int, guide: GuideDep, request: Request) -> Response:
    """Strona albo obraz, z którego pochodzi znalezisko. Zawsze narysowane od nowa, nigdy oryginalny plik."""
    entry = next((entry for entry in guide.files if entry["id"] == number), None)
    if entry is None or entry["kind"] in {"text", "font"} or not 1 <= page <= min(entry["pages"], guide_pages.MAX_PAGES):
        raise HTTPException(404, "Nie ma podglądu tego źródła.")
    path = brand_guide.folder(request.app.state.settings.data_dir, guide) / entry["stored"]
    try:
        image = (guide_pages.on_background(guide_pages.picture(path, entry["kind"])) if entry.get("look")
                 else guide_pages.page_image(path, page))
    except MaterialError as error:
        raise HTTPException(422, str(error)) from error
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85)
    return Response(buffer.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{guide_id}/logos/{number}")
def logo(number: int, guide: GuideDep, request: Request) -> FileResponse:
    path = brand_guide.folder(request.app.state.settings.data_dir, guide) / f"logo-{number}.png"
    if not path.is_file():
        raise HTTPException(404, "Nie ma tej wersji logo.")
    return FileResponse(path, media_type="image/png")


@router.post("/{guide_id}/create", status_code=status.HTTP_201_CREATED)
def create(choice: GuideChoice, guide: GuideDep, session: SessionDep, request: Request) -> dict:
    try:
        brand, notes = brand_guide.create_brand(session, request.app.state.settings.data_dir, guide, choice)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    return {"brand_id": brand.id, "name": brand.name, "notes": notes}


@router.delete("/{guide_id}", status_code=status.HTTP_204_NO_CONTENT)
def discard(guide: GuideDep, session: SessionDep, request: Request) -> None:
    try:
        brand_guide.discard(session, request.app.state.settings.data_dir, guide)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
