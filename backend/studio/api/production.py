"""Produkcja: projekty tekstów z tematów albo ręczne, szkic agentów, poprawki, akceptacja."""

import io
import re
import zipfile

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, field_validator

from studio.api.deps import BrandDep, SessionDep
from studio.catalog.process import FORMATS, PLATFORMS
from studio.models import ChangeLog, ProductionImage, ProductionItem, Topic, now
from studio.services import graphics, production
from studio.services.jobs import JobError

router = APIRouter(prefix="/api/brands/{brand_id}/production", tags=["production"])
FORMAT_KEYS = {option.key for option in FORMATS}
PLATFORM_KEYS = {option.key for option in PLATFORMS}


class ProjectIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    brief: str = Field(default="", max_length=2000)
    format: str
    platform: str
    topic_id: int | None = None

    @field_validator("format")
    @classmethod
    def _format(cls, value: str) -> str:
        if value not in FORMAT_KEYS:
            raise ValueError("Nieznany format")
        return value

    @field_validator("platform")
    @classmethod
    def _platform(cls, value: str) -> str:
        if value not in PLATFORM_KEYS:
            raise ValueError("Nieznany serwis")
        return value


class FeedbackIn(BaseModel):
    feedback: str = Field(min_length=3, max_length=1000)


class ApprovalIn(BaseModel):
    approval: str = Field(pattern="^(manual|auto)$")


def _item(session: SessionDep, brand_id: str, item_id: int) -> ProductionItem:
    item = session.get(ProductionItem, item_id)
    if item is None or item.brand_id != brand_id:
        raise HTTPException(404, "Nie ma takiego projektu.")
    return item


def _with_images(session: SessionDep, item: ProductionItem) -> dict:
    return {**item.model_dump(), "images": graphics.images_of(session, item.id)}


def _overview(session: SessionDep, brand_id: str) -> dict:
    return {
        "items": [_with_images(session, item) for item in production.items_of(session, brand_id)],
        "waiting_topics": production.waiting_topics(session, brand_id),
        "approval": production.settings_for(session, brand_id).approval,
        "stats": production.approval_stats(session, brand_id),
    }


@router.get("")
def overview(brand: BrandDep, session: SessionDep) -> dict:
    return _overview(session, brand.id)


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def create(data: ProjectIn, brand: BrandDep, session: SessionDep, request: Request) -> ProductionItem:
    if data.topic_id is not None:
        topic = session.get(Topic, data.topic_id)
        if topic is None or topic.brand_id != brand.id:
            raise HTTPException(404, "Nie ma takiego tematu.")
    try:
        item = production.create(request.app.state.jobs, brand.id, data.title.strip(), data.brief.strip(),
                                 data.format, data.platform, data.topic_id)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    return session.get(ProductionItem, item.id)


@router.put("/{item_id}/content")
def edit(item_id: int, data: production.Draft, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    item = _item(session, brand.id, item_id)
    if item.status != "to_approve":
        raise HTTPException(409, "Ten materiał nie czeka na akceptację.")
    item.content, item.edited, item.updated_at = data.model_dump(), True, now()
    session.add(item)
    session.commit()
    graphics.recompose(session, request.app.state.settings.data_dir, item)
    session.refresh(item)
    return _with_images(session, item)


@router.post("/{item_id}/revise", status_code=status.HTTP_202_ACCEPTED)
def revise(item_id: int, data: FeedbackIn, brand: BrandDep, session: SessionDep, request: Request) -> ProductionItem:
    item = _item(session, brand.id, item_id)
    if item.status not in {"to_approve", "failed", "approved"}:
        raise HTTPException(409, "Agenci właśnie pracują nad tym materiałem.")
    try:
        production.revise(request.app.state.jobs, item, data.feedback.strip())
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    session.refresh(item)
    return item


@router.post("/{item_id}/approve")
def approve(item_id: int, brand: BrandDep, session: SessionDep) -> ProductionItem:
    item = _item(session, brand.id, item_id)
    if item.status != "to_approve":
        raise HTTPException(409, "Ten materiał nie czeka na akceptację.")
    item.status, item.updated_at = "approved", now()
    session.add(item)
    session.add(ChangeLog(brand_id=brand.id, area="production", summary=f"Zatwierdzono: {item.title}"))
    session.commit()
    session.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> None:
    item = _item(session, brand.id, item_id)
    images = graphics.images_of(session, item.id)
    if item.status == "generating" or any(image.status == "generating" for image in images):
        raise HTTPException(409, "Agenci właśnie pracują nad tym materiałem. Poczekaj na wynik.")
    graphics.remove_all(session, request.app.state.settings.data_dir, item)
    session.delete(item)
    session.commit()


@router.post("/{item_id}/images", status_code=status.HTTP_202_ACCEPTED)
def make_images(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Przygotowuje brakujące grafiki projektu (gotowe zostają bez zmian)."""
    item = _item(session, brand.id, item_id)
    try:
        graphics.start(request.app.state.jobs, item.id, only_missing=True)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    session.refresh(item)
    return _with_images(session, item)


@router.post("/{item_id}/images/{image_id}/again", status_code=status.HTTP_202_ACCEPTED)
def make_image_again(item_id: int, image_id: int, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    item = _item(session, brand.id, item_id)
    image = session.get(ProductionImage, image_id)
    if image is None or image.item_id != item.id:
        raise HTTPException(404, "Nie ma takiej grafiki.")
    try:
        graphics.start(request.app.state.jobs, item.id, only_missing=False, image_id=image.id)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    session.refresh(item)
    return _with_images(session, item)


@router.get("/{item_id}/images/{image_id}")
def image_file(item_id: int, image_id: int, brand: BrandDep, session: SessionDep, request: Request) -> FileResponse:
    item = _item(session, brand.id, item_id)
    image = session.get(ProductionImage, image_id)
    path = graphics.folder(request.app.state.settings.data_dir, item) / image.image if image and image.image else None
    if image is None or image.item_id != item.id or path is None or not path.is_file():
        raise HTTPException(404, "Tej grafiki jeszcze nie ma.")
    return FileResponse(path, media_type="image/png", filename=f"{_slug(item.title)}-{image.index + 1}.png",
                        content_disposition_type="inline", headers={"Cache-Control": "no-cache"})


@router.get("/{item_id}/images.zip")
def images_zip(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> Response:
    item = _item(session, brand.id, item_id)
    base = graphics.folder(request.app.state.settings.data_dir, item)
    ready = [image for image in graphics.images_of(session, item.id) if image.image and (base / image.image).is_file()]
    if not ready:
        raise HTTPException(404, "Ten projekt nie ma jeszcze grafik.")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for image in ready:
            archive.write(base / image.image, f"{_slug(item.title)}-{image.index + 1}.png")
    name = f"{_slug(item.title)}-grafiki.zip"
    return Response(buffer.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _slug(text: str) -> str:
    table = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
    return re.sub(r"[^a-z0-9]+", "-", text.translate(table).lower()).strip("-")[:50] or "projekt"


@router.put("/settings/approval")
def set_approval(data: ApprovalIn, brand: BrandDep, session: SessionDep) -> dict:
    settings = production.settings_for(session, brand.id)
    settings.approval = data.approval
    session.add(settings)
    session.commit()
    return _overview(session, brand.id)
