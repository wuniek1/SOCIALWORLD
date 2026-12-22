"""Publikacja: kalendarz, pakiet do publikacji, oznaczanie publikacji i wyniki z wnioskami."""

from contextlib import contextmanager
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlmodel import select

from studio.api.deps import BrandDep, SecretBoxDep, SessionDep
from studio.models import ProductionItem, Publication
from studio.services import delivery, lessons, llm, publishing
from studio.services.ai import AIError
from studio.services.publishing import PublishingError
from studio.services.results import results as results_of
from studio.services.zernio import ZernioError

router = APIRouter(prefix="/api/brands/{brand_id}/publishing", tags=["publishing"])


class ScheduleIn(BaseModel):
    item_id: int
    platform: str = Field(max_length=20)
    scheduled_at: datetime
    channel_id: int | None = None


class RescheduleIn(BaseModel):
    scheduled_at: datetime


class PublishedIn(BaseModel):
    post_url: str = Field(pattern=r"^https?://\S+$", max_length=500)


class MetricsIn(BaseModel):
    views: int | None = Field(default=None, ge=0)
    likes: int | None = Field(default=None, ge=0)
    comments: int | None = Field(default=None, ge=0)
    shares: int | None = Field(default=None, ge=0)
    saves: int | None = Field(default=None, ge=0)


def _publication(session, brand_id: str, publication_id: int) -> Publication:
    publication = session.get(Publication, publication_id)
    if publication is None or publication.brand_id != brand_id:
        raise HTTPException(404, "Nie ma takiej publikacji.")
    return publication


@contextmanager
def _explained():
    """Błędy publikacji i Zernio jako komunikat dla użytkownika."""
    try:
        yield
    except PublishingError as error:
        raise HTTPException(409, str(error)) from error
    except ZernioError as error:
        raise HTTPException(502, str(error)) from error


def _overview(session, brand_id: str) -> dict:
    items = publishing.publications_of(session, brand_id)
    taken = {p.item_id for p in items if p.status != "skipped"}
    approved = session.exec(select(ProductionItem).where(ProductionItem.brand_id == brand_id,
                                                         ProductionItem.status == "approved")).all()
    return {
        "items": [{**publishing.view(session, publication),
                   "connected": delivery.account_for(session, publication) is not None} for publication in items],
        "ready": [{"id": item.id, "title": item.title, "format": item.format, "platform": item.platform}
                  for item in approved if item.id not in taken],
        "accounts": {platform: [{"id": c.id, "title": c.title or c.handle} for c in
                                publishing.own_accounts(session, brand_id, platform)]
                     for platform in publishing.PLATFORM_NAMES},
    }


@router.get("")
def overview(brand: BrandDep, session: SessionDep) -> dict:
    return _overview(session, brand.id)


@router.post("", status_code=status.HTTP_201_CREATED)
def schedule(data: ScheduleIn, brand: BrandDep, session: SessionDep) -> dict:
    item = session.get(ProductionItem, data.item_id)
    if item is None:
        raise HTTPException(404, "Nie ma takiego materiału.")
    try:
        publishing.schedule(session, brand.id, item, data.platform, data.scheduled_at, data.channel_id)
    except PublishingError as error:
        raise HTTPException(422, str(error)) from error
    return _overview(session, brand.id)


@router.patch("/{publication_id}")
def reschedule(publication_id: int, data: RescheduleIn, brand: BrandDep, session: SessionDep) -> dict:
    with _explained():
        publishing.reschedule(session, _publication(session, brand.id, publication_id), data.scheduled_at)
    return _overview(session, brand.id)


@router.post("/{publication_id}/published")
def published(publication_id: int, data: PublishedIn, brand: BrandDep, session: SessionDep) -> dict:
    with _explained():
        publishing.mark_published(session, _publication(session, brand.id, publication_id), data.post_url)
    return _overview(session, brand.id)


@router.put("/{publication_id}/metrics")
def metrics(publication_id: int, data: MetricsIn, brand: BrandDep, session: SessionDep) -> dict:
    publishing.save_metrics(session, _publication(session, brand.id, publication_id), data.model_dump())
    return {"results": results_of(session, brand.id)}


@router.delete("/{publication_id}")
def remove(publication_id: int, brand: BrandDep, session: SessionDep) -> dict:
    publication = _publication(session, brand.id, publication_id)
    with _explained():
        publishing.ensure_not_sent(publication)
    session.delete(publication)
    session.commit()
    return _overview(session, brand.id)


@router.get("/{publication_id}/delivery")
def delivery_preview(publication_id: int, brand: BrandDep, session: SessionDep, request: Request,
                     box: SecretBoxDep) -> dict:
    """Podgląd przed zgodą: konto, opis, pliki i wybory, których wymaga serwis."""
    publication = _publication(session, brand.id, publication_id)
    with _explained(), request.app.state.http() as http:
        return delivery.preview(session, request.app.state.settings.data_dir, publication,
                                delivery.client_for(session, box, http))


@router.post("/{publication_id}/delivery", status_code=status.HTTP_202_ACCEPTED)
def deliver(publication_id: int, consent: delivery.Consent, brand: BrandDep, session: SessionDep,
            request: Request) -> dict:
    """Zgoda użytkownika: Studio wysyła materiał do Zernio, od razu albo na zaplanowany termin."""
    publication = _publication(session, brand.id, publication_id)
    with _explained():
        delivery.start(request.app.state.jobs, session, publication, consent)
    session.expire_all()
    return _overview(session, brand.id)


@router.delete("/{publication_id}/delivery")
def withdraw(publication_id: int, brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep) -> dict:
    publication = _publication(session, brand.id, publication_id)
    with _explained(), request.app.state.http() as http:
        delivery.cancel(session, publication, delivery.client_for(session, box, http))
    return _overview(session, brand.id)


@router.get("/package/{item_id}")
def package(item_id: int, brand: BrandDep, session: SessionDep, request: Request) -> Response:
    item = session.get(ProductionItem, item_id)
    if item is None or item.brand_id != brand.id:
        raise HTTPException(404, "Nie ma takiego materiału.")
    content = publishing.package(request.app.state.settings.data_dir, session, item)
    return Response(content, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="publikacja-{item.id}.zip"'})


@router.get("/results")
def results(brand: BrandDep, session: SessionDep) -> dict:
    return {"results": results_of(session, brand.id)}


@router.get("/insights")
def proposals(brand: BrandDep, session: SessionDep) -> dict:
    return {"insights": lessons.proposals(session, brand.id)}


@router.post("/insights")
def insights(brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep) -> dict:
    """Wnioski Analityka wyników do przejrzenia; do pamięci marki trafiają te, które zatwierdzisz."""
    problem = llm.missing(session, box, brand.id, ["performance_analyst"])
    if problem:
        raise HTTPException(409, problem)
    try:
        with request.app.state.http() as http:
            analyst, model = llm.brain_for(session, box, http, brand.id, "performance_analyst")
            return {"insights": lessons.propose(session, brand, analyst), "model": model}
    except lessons.LessonsError as error:
        raise HTTPException(409, str(error)) from error
    except AIError as error:
        raise HTTPException(422, str(error)) from error
