"""Edytor wideo: montaż rolki, podgląd warstw i napisów, źródła na osi czasu i nowa wersja pliku."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request, status
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from studio.api.deps import BrandDep, SessionDep
from studio.models import ProductionItem
from studio.services import editing, montage, video
from studio.services.jobs import JobError, launch

router = APIRouter(prefix="/api/brands/{brand_id}/production/{item_id}/video/edit", tags=["editor"])
Source = Annotated[str, PathParam(pattern=r"^((scene|material):\d{1,9}|voice|music|logo)$")]


class PictureIn(BaseModel):
    """Obraz do podglądu: warstwa albo napis z wyróżnionym słowem."""

    layer: editing.Layer | None = None
    caption: str = Field(default="", max_length=300)
    active: int | None = Field(default=None, ge=0, le=100)
    style: str = Field(default=montage.DEFAULT_CAPTION_STYLE, max_length=20)


def _reel(item_id: int, brand, session, request: Request) -> editing.Reel:
    item = session.get(ProductionItem, item_id)
    if not item or item.brand_id != brand.id:
        raise HTTPException(404, "Nie ma takiego projektu.")
    try:
        return video.reel_of(session, request.app.state.settings.data_dir, item, video.editable(session, item))
    except JobError as error:
        raise HTTPException(409, str(error)) from error


def _captions(reel: editing.Reel, edit: editing.Edit) -> list[dict]:
    return [{"start": round(start, 3), "end": round(end, 3), "text": text, "active": active}
            for start, end, text, active in montage.caption_frames(editing.captions_of(reel, edit))]


@router.get("")
def open_edit(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Montaż rolki: zapisany przez człowieka albo ułożony przez Załogę."""
    reel = _reel(item_id, brand, session, request)
    edit = video.edit_of(reel)
    width, height = reel.size
    return {"title": reel.item.title, "size": [width, height], "caption_top": montage.caption_top(reel.size) / height,
            "edit": edit.model_dump(), "edited": bool(reel.video.plan.get("edit")), "ready": bool(reel.video.plan.get("edit_ready")),
            "captions": _captions(reel, edit), "words": reel.words, "presets": editing.presets(),
            "music": bool(reel.video.music_file), "logo": reel.logo is not None,
            "scenes": len(reel.video.plan["scenes"])}


@router.put("")
def save_edit(item_id: int, data: editing.Edit, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Zapis roboczy. Zwraca napisy policzone dla nowego montażu."""
    reel = _reel(item_id, brand, session, request)
    try:
        for source in editing.sources(data):
            reel.file(source)
    except editing.EditError as error:
        raise HTTPException(422, str(error)) from error
    video.save_edit(session, reel.video, data)
    return {"captions": _captions(reel, data)}


@router.delete("", status_code=status.HTTP_202_ACCEPTED)
def drop_edit(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> None:
    """Powrót do wersji Załogi."""
    _reel(item_id, brand, session, request)
    video.drop_edit(request.app.state.jobs, item_id)


@router.post("/render", status_code=status.HTTP_202_ACCEPTED)
def render_edit(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> None:
    """Nowa wersja pliku MP4 z zapisanego montażu, bez kosztów."""
    _reel(item_id, brand, session, request)
    video.render_edit(request.app.state.jobs, item_id)


@router.post("/picture")
def picture(item_id: int, data: PictureIn, brand: BrandDep, session: SessionDep, request: Request) -> Response:
    """Obraz warstwy albo napisu, ten sam, który trafi do pliku."""
    reel = _reel(item_id, brand, session, request)
    try:
        image = editing.picture(reel, data.layer) if data.layer else editing.caption(reel, data.caption, data.active, data.style)
    except editing.EditError as error:
        raise HTTPException(422, str(error)) from error
    return Response(editing.png(image), media_type="image/png")


def _file(reel: editing.Reel, source: str) -> tuple[Path, str]:
    try:
        return reel.file(source)
    except editing.EditError as error:
        raise HTTPException(404, str(error)) from error


@router.get("/sources/{source}")
def source_info(item_id: int, source: Source, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Opis źródła. Dla nagrania, którego przeglądarka nie odtworzy, w tle powstaje lekka kopia do podglądu."""
    reel = _reel(item_id, brand, session, request)
    path, kind = _file(reel, source)
    try:
        info = editing.source_info(reel, source)
    except (editing.EditError, montage.MontageError) as error:
        raise HTTPException(422, str(error)) from error
    if kind == "video" and not info["ready"]:
        launch(request.app.state.jobs, editing.make_playable, path)
    return info


@router.get("/sources/{source}/file")
def source_file(item_id: int, source: Source, brand: BrandDep, session: SessionDep, request: Request) -> FileResponse:
    path, kind = _file(_reel(item_id, brand, session, request), source)
    shown = editing.playable(path) if kind == "video" else path
    if shown is None:
        raise HTTPException(409, "Podgląd tego nagrania jeszcze powstaje.")
    return FileResponse(shown)


@router.get("/sources/{source}/thumb")
def source_thumb(item_id: int, source: Source, brand: BrandDep, session: SessionDep, request: Request) -> FileResponse:
    path, kind = _file(_reel(item_id, brand, session, request), source)
    return FileResponse(editing.thumbnail(path) if kind == "video" else path)
