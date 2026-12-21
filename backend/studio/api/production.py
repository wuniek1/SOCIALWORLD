"""Produkcja: projekty tekstów z tematów albo ręczne, szkic agentów, poprawki, akceptacja."""

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from studio.api.deps import BrandDep, SessionDep
from studio.catalog.process import FORMATS, PLATFORMS
from studio.models import ChangeLog, ProductionItem, Topic, now
from studio.services import production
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


def _overview(session: SessionDep, brand_id: str) -> dict:
    return {
        "items": production.items_of(session, brand_id),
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
def edit(item_id: int, data: production.Draft, brand: BrandDep, session: SessionDep) -> ProductionItem:
    item = _item(session, brand.id, item_id)
    if item.status != "to_approve":
        raise HTTPException(409, "Ten materiał nie czeka na akceptację.")
    item.content, item.edited, item.updated_at = data.model_dump(), True, now()
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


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
def delete(item_id: int, brand: BrandDep, session: SessionDep) -> None:
    item = _item(session, brand.id, item_id)
    if item.status == "generating":
        raise HTTPException(409, "Agenci właśnie pracują nad tym materiałem. Poczekaj na szkic.")
    session.delete(item)
    session.commit()


@router.put("/settings/approval")
def set_approval(data: ApprovalIn, brand: BrandDep, session: SessionDep) -> dict:
    settings = production.settings_for(session, brand.id)
    settings.approval = data.approval
    session.add(settings)
    session.commit()
    return _overview(session, brand.id)
