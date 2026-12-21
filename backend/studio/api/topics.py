"""Tematy: ustawienia cotygodniowego przeglądu, uruchomienie, stan przeglądu i lista tematów."""

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlmodel import select

from studio.api.deps import BrandDep, SessionDep
from studio.models import ChangeLog, Topic, TopicRun
from studio.services import topic_jobs, topics

router = APIRouter(prefix="/api/brands/{brand_id}/topics", tags=["topics"])
STATUSES = "^(new|saved|production|dismissed)$"


class SettingsIn(BaseModel):
    weekly: bool  # raz w tygodniu albo wcale: częstszy research to głównie koszt
    weekday: int = Field(ge=0, le=6)
    time: str = Field(pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")
    focus: str = Field(default="", max_length=300)


class StatusIn(BaseModel):
    status: str = Field(pattern=STATUSES)


@router.get("/settings")
def get_settings(brand: BrandDep, session: SessionDep):
    return topics.settings_for(session, brand)


@router.put("/settings")
def save_settings(data: SettingsIn, brand: BrandDep, session: SessionDep):
    settings = topics.settings_for(session, brand)
    for field, value in data.model_dump().items():
        setattr(settings, field, value.strip() if isinstance(value, str) else value)
    session.add(settings)
    session.commit()
    session.refresh(settings)
    return settings


@router.post("/run", status_code=status.HTTP_202_ACCEPTED)
def run(brand: BrandDep, request: Request) -> TopicRun:
    try:
        return topic_jobs.start(request.app.state.jobs, brand.id, "manual")
    except topic_jobs.JobError as error:
        raise HTTPException(409, str(error)) from error


@router.get("/runs/latest")
def latest_run(brand: BrandDep, session: SessionDep) -> TopicRun | None:
    topic_jobs.running(session, brand.id)
    return session.exec(select(TopicRun).where(TopicRun.brand_id == brand.id)
                        .order_by(TopicRun.started_at.desc())).first()


@router.get("")
def list_topics(brand: BrandDep, session: SessionDep, status: str | None = None) -> list[Topic]:
    return topics.topics_of(session, brand.id, status)


@router.patch("/{topic_id}")
def set_status(topic_id: int, data: StatusIn, brand: BrandDep, session: SessionDep) -> Topic:
    topic = session.get(Topic, topic_id)
    if topic is None or topic.brand_id != brand.id:
        raise HTTPException(404, "Nie znaleziono tematu.")
    topic.status = data.status
    session.add(topic)
    if data.status == "production":
        session.add(ChangeLog(brand_id=brand.id, area="topics", summary=f"Do produkcji: {topic.title}"))
    session.commit()
    session.refresh(topic)
    return topic
