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
from studio.services import graphics, production, publishing, recordings, subjects, video, visual_review
from studio.services.jobs import JobError
from studio.services.prompts import agent_of, member_of

router = APIRouter(prefix="/api/brands/{brand_id}/production", tags=["production"])
FORMAT_KEYS = {option.key for option in FORMATS}
PLATFORM_KEYS = {option.key for option in PLATFORMS}


class ProjectIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    brief: str = Field(default="", max_length=2000)
    format: str
    platform: str
    topic_id: int | None = None
    segment_id: int | None = None  # dla kogo: segment odbiorców marki
    author: str = Field(default="", max_length=60)  # własny agent marki; puste: autora wybiera Studio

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


class SubjectsIn(BaseModel):
    asset_ids: list[int] = Field(max_length=30)


class ApprovalIn(BaseModel):
    approval: str = Field(pattern="^(manual|auto)$")


class AnimateIn(BaseModel):
    live: bool = False
    new_clip: bool = False


class VisualIn(BaseModel):
    prompt: str = Field(default="", max_length=1200)


class ImageAgainIn(BaseModel):
    prompt: str = Field(default="", max_length=4000)
    own: bool = False  # opis napisany przez człowieka: trafia do generatora bez stylu serii
    quality: str = Field(default="medium", pattern="^(medium|high)$")


class RecordingIn(BaseModel):
    asset_id: int
    start: float = Field(default=0, ge=0)
    end: float = Field(gt=0)
    sound: bool = True


class QualityIn(BaseModel):
    video_quality: str = Field(pattern="^(std|pro)$")


def _item(session: SessionDep, brand_id: str, item_id: int) -> ProductionItem:
    item = session.get(ProductionItem, item_id)
    if item is None or item.brand_id != brand_id:
        raise HTTPException(404, "Nie ma takiego projektu.")
    return item


def _with_images(session: SessionDep, item: ProductionItem) -> dict:
    author = agent_of(member_of(session, item.brand_id, item.author), item.author).name
    return {**item.model_dump(), "author_name": author,
            "subjects": [asset.id for asset in subjects.chosen(session, item)], "images": graphics.images_of(session, item.id),
            "video": video.view(video.video_of(session, item.id)),
            "reviews": {kind: visual_review.view(session, item, kind) for kind in visual_review.KINDS}}


@router.post("/{item_id}/review/{kind}", status_code=status.HTTP_202_ACCEPTED)
def review_visually(item_id: int, kind: str, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Ocena wizualna gotowych grafik albo rolki przez GPT-6.3 Astra (w tle)."""
    item = _item(session, brand.id, item_id)
    if kind not in visual_review.KINDS:
        raise HTTPException(404, "Nie ma takiej oceny.")
    try:
        visual_review.start(request.app.state.jobs, item.id, kind)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    session.expire_all()
    return _with_images(session, session.get(ProductionItem, item.id))


def _overview(session: SessionDep, brand_id: str) -> dict:
    return {
        "items": [_with_images(session, item) for item in production.items_of(session, brand_id)],
        "waiting_topics": production.waiting_topics(session, brand_id),
        "approval": production.settings_for(session, brand_id).approval,
        "video_quality": production.settings_for(session, brand_id).video_quality,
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
                                 data.format, data.platform, data.topic_id, data.segment_id, data.author)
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


@router.put("/{item_id}/subjects")
def choose_subjects(item_id: int, data: SubjectsIn, brand: BrandDep, session: SessionDep) -> dict:
    """Zdjęcia produktu, osoby albo miejsca, które grafiki i rolka mają zachować."""
    item = _item(session, brand.id, item_id)
    try:
        subjects.choose(session, item, data.asset_ids)
    except subjects.SubjectError as error:
        session.rollback()
        raise HTTPException(422, str(error)) from error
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
    current = video.video_of(session, item.id)
    if current and current.status == "generating":
        raise HTTPException(409, "Wideo właśnie powstaje. Poczekaj na wynik.")
    if publishing.in_delivery(session, item):
        raise HTTPException(409, "Ten materiał jest zlecony do publikacji. Najpierw wycofaj go w High Tide.")
    publishing.remove_all(session, item)
    visual_review.remove_all(session, item)
    video.remove_all(session, item)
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
    session.expire_all()  # grafiki zmieniła praca w tle: świeży odczyt z bazy
    return _with_images(session, item)


@router.post("/{item_id}/alternative")
def choose_alternative(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Druga propozycja szkicu staje się bieżącą (bieżąca zostaje do ponownego wyboru)."""
    item = _item(session, brand.id, item_id)
    if item.status not in {"to_approve", "approved"}:
        raise HTTPException(409, "Propozycję wybierzesz, gdy szkic jest gotowy.")
    try:
        production.swap_alternative(session, request.app.state.settings.data_dir, item)
    except production.ProductionError as error:
        raise HTTPException(409, str(error)) from error
    session.expire_all()
    return _with_images(session, session.get(ProductionItem, item.id))


@router.post("/{item_id}/images/recompose")
def recompose_images(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Nakłada tekst na istniejące tła w aktualnym układzie i kolorach marki (bez kosztów)."""
    item = _item(session, brand.id, item_id)
    graphics.recompose(session, request.app.state.settings.data_dir, item)
    session.expire_all()
    return _with_images(session, session.get(ProductionItem, item.id))


@router.post("/{item_id}/images/{image_id}/again", status_code=status.HTTP_202_ACCEPTED)
def make_image_again(item_id: int, image_id: int, brand: BrandDep, session: SessionDep, request: Request,
                     data: ImageAgainIn | None = None) -> dict:
    """Nowe tło grafiki; z opisem (własnym albo z oceny wizualnej) bez nowego opisu od Grafika."""
    data = data or ImageAgainIn()
    item = _item(session, brand.id, item_id)
    image = session.get(ProductionImage, image_id)
    if image is None or image.item_id != item.id:
        raise HTTPException(404, "Nie ma takiej grafiki.")
    try:
        graphics.start(request.app.state.jobs, item.id, only_missing=False, image_id=image.id,
                       prompt=data.prompt.strip(), own=data.own, quality=data.quality)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    session.expire_all()  # grafiki zmieniła praca w tle: świeży odczyt z bazy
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


@router.get("/{item_id}/images/{image_id}/animate/quote")
def animation_quote(item_id: int, image_id: int, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Cena żywego tła (Higgsfield podaje ją za darmo); null, gdy jej nie podał."""
    item = _item(session, brand.id, item_id)
    try:
        return {"usd": graphics.live_quote(request.app.state.jobs, item.id, image_id)}
    except JobError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/{item_id}/images/{image_id}/animate", status_code=status.HTTP_202_ACCEPTED)
def animate_image(item_id: int, image_id: int, data: AnimateIn, brand: BrandDep, session: SessionDep,
                  request: Request) -> dict:
    """Animowana grafika MP4: ruch kamery (bez kosztów) albo żywe tło od Kling."""
    item = _item(session, brand.id, item_id)
    try:
        graphics.animate(request.app.state.jobs, item.id, image_id, data.live, data.new_clip)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    session.expire_all()
    return _with_images(session, session.get(ProductionItem, item.id))


@router.get("/{item_id}/images/{image_id}/motion")
def motion_file(item_id: int, image_id: int, brand: BrandDep, session: SessionDep, request: Request,
                download: bool = False) -> FileResponse:
    item = _item(session, brand.id, item_id)
    image = session.get(ProductionImage, image_id)
    path = graphics.folder(request.app.state.settings.data_dir, item) / image.motion if image and image.motion else None
    if image is None or image.item_id != item.id or path is None or not path.is_file():
        raise HTTPException(404, "Ta grafika nie ma jeszcze animacji.")
    return FileResponse(path, media_type="video/mp4", filename=f"{_slug(item.title)}-{image.index + 1}.mp4",
                        content_disposition_type="attachment" if download else "inline")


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


@router.put("/settings/video-quality")
def set_video_quality(data: QualityIn, brand: BrandDep, session: SessionDep) -> dict:
    settings = production.settings_for(session, brand.id)
    settings.video_quality = data.video_quality
    session.add(settings)
    session.commit()
    return _overview(session, brand.id)


def _start_video(item_id: int, brand, session, request: Request, reset: str = "", scene: int | None = None,
                 visual: str = "") -> dict:
    item = _item(session, brand.id, item_id)
    try:
        video.start(request.app.state.jobs, item.id, reset, scene, visual)
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    session.expire_all()
    return _with_images(session, session.get(ProductionItem, item.id))


@router.get("/{item_id}/video/quote")
def video_quote(item_id: int, brand: BrandDep, session: SessionDep, request: Request, reset: str = "",
                scene: int | None = None) -> dict:
    """Wycena przed zleceniem: te same etapy co start, bez płatnych wywołań."""
    item = _item(session, brand.id, item_id)
    if reset not in {"", "voice", "clip", "music"}:
        raise HTTPException(422, "Nieznany rodzaj wyceny.")
    try:
        return video.quote(request.app.state.jobs, item.id, reset, scene)
    except JobError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/{item_id}/video", status_code=status.HTTP_202_ACCEPTED)
def make_video(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Przygotowuje wideo: tylko etapy, których jeszcze brakuje (po błędzie kończy od miejsca przerwania)."""
    return _start_video(item_id, brand, session, request)


@router.post("/{item_id}/video/scenes/{index}/again", status_code=status.HTTP_202_ACCEPTED)
def make_scene_again(item_id: int, index: int, brand: BrandDep, session: SessionDep, request: Request,
                     data: VisualIn | None = None) -> dict:
    """Nowe ujęcie sceny; z opisem (np. z oceny wizualnej) ujęcie powstaje według niego."""
    return _start_video(item_id, brand, session, request, "clip", index, data.prompt if data else "")


def _set_recording(item_id: int, index: int, brand, session, request: Request, chosen: dict | None) -> dict:
    item = _item(session, brand.id, item_id)
    try:
        video.set_recording(request.app.state.jobs, item.id, index, chosen)
    except recordings.RecordingError as error:
        raise HTTPException(422, str(error)) from error
    except JobError as error:
        raise HTTPException(409, str(error)) from error
    session.expire_all()
    return _with_images(session, session.get(ProductionItem, item.id))


@router.put("/{item_id}/video/scenes/{index}/recording")
def use_recording(item_id: int, index: int, data: RecordingIn, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Własne nagranie z Materiałów w scenie rolki, od wybranej do wybranej sekundy (bez kosztów)."""
    return _set_recording(item_id, index, brand, session, request, data.model_dump())


@router.delete("/{item_id}/video/scenes/{index}/recording")
def drop_recording(item_id: int, index: int, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    return _set_recording(item_id, index, brand, session, request, None)


@router.post("/{item_id}/video/voice/again", status_code=status.HTTP_202_ACCEPTED)
def make_voice_again(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    return _start_video(item_id, brand, session, request, "voice")


@router.post("/{item_id}/video/music", status_code=status.HTTP_202_ACCEPTED)
def add_music(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    return _start_video(item_id, brand, session, request, "music")


@router.post("/{item_id}/video/montage", status_code=status.HTTP_202_ACCEPTED)
def make_montage_again(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    return _start_video(item_id, brand, session, request, "montage")


@router.get("/{item_id}/video/file")
def video_file(item_id: int, brand: BrandDep, session: SessionDep, request: Request,
               download: bool = False) -> FileResponse:
    item = _item(session, brand.id, item_id)
    current = video.video_of(session, item.id)
    path = video.folder(request.app.state.settings.data_dir, item) / current.video_file \
        if current and current.video_file else None
    if path is None or not path.is_file():
        raise HTTPException(404, "Wideo jeszcze nie jest gotowe.")
    return FileResponse(path, media_type="video/mp4", filename=f"{_slug(item.title)}.mp4",
                        content_disposition_type="attachment" if download else "inline")


@router.get("/{item_id}/video/scenes/{index}/frame")
def scene_frame(item_id: int, index: int, brand: BrandDep, session: SessionDep, request: Request) -> FileResponse:
    """Kadr w stylu marki, od którego zaczyna się ujęcie sceny."""
    item = _item(session, brand.id, item_id)
    current = video.video_of(session, item.id)
    scenes = current.plan.get("scenes", []) if current else []
    name = scenes[index].get("frame_file", "") if 0 <= index < len(scenes) else ""
    path = video.folder(request.app.state.settings.data_dir, item) / name if name else None
    if path is None or not path.is_file():
        raise HTTPException(404, "Ta scena nie ma kadru.")
    return FileResponse(path, media_type="image/png")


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
