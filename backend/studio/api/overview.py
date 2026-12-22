"""Przypływ i Ster: przegląd marki, strumień zmian (SSE) oraz plan Załogi z polecenia."""

import asyncio
from contextlib import suppress
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, func, select

from studio.api.deps import BrandDep, SecretBoxDep, SessionDep
from studio.models import Brand, Notification
from studio.services import llm, ster
from studio.services.ai import AIError
from studio.services.overview import brand_overview, fingerprint, week_start

router = APIRouter(prefix="/api/brands/{brand_id}", tags=["overview"])
CHECK_SECONDS = 2.0
KEEPALIVE_SECONDS = 20.0


@router.get("/overview")
def read_overview(brand: BrandDep, session: SessionDep, week: date | None = None) -> dict:
    moment = datetime.now().astimezone()
    return brand_overview(session, brand, week_start(week or moment.date()), moment)


def state_of(engine, brand_id: str) -> str:
    """Skrót wszystkiego, co pokazuje Przypływ i dzwonek: fala, praca w tle, kalendarz, ostatnie powiadomienie."""
    moment = datetime.now().astimezone()
    with Session(engine) as session:
        brand = session.get(Brand, brand_id)
        if brand is None:
            return ""
        data = brand_overview(session, brand, week_start(moment.date()), moment)
        data["notification"] = session.exec(select(func.max(Notification.id))).one()
    return fingerprint(data)


@router.get("/stream")
async def stream(brand_id: str, request: Request) -> StreamingResponse:
    """Wysyła „change”, gdy stan marki się zmieni. Przeglądarka wtedy wczytuje przegląd na nowo.
    Bez sesji z zależności: połączenie trwa długo, a każde sprawdzenie otwiera własną, krótką sesję."""
    engine, stopping = request.app.state.engine, request.app.state.stopping
    if not await run_in_threadpool(state_of, engine, brand_id):
        raise HTTPException(404, "Nie znaleziono marki.")

    async def events():
        last, quiet = None, 0.0
        while not stopping.is_set() and not await request.is_disconnected():
            current = await run_in_threadpool(state_of, engine, brand_id)
            if current != last:
                last, quiet = current, 0.0
                yield f"event: change\ndata: {current}\n\n"
            elif quiet >= KEEPALIVE_SECONDS:
                quiet = 0.0
                yield ": ping\n\n"
            with suppress(TimeoutError):
                await asyncio.wait_for(stopping.wait(), CHECK_SECONDS)
            quiet += CHECK_SECONDS

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class CommandIn(BaseModel):
    text: str = Field(min_length=8, max_length=500)


@router.post("/ster")
def plan_command(data: CommandIn, brand: BrandDep, session: SessionDep, box: SecretBoxDep, request: Request) -> dict:
    """Ster: Producent zamienia polecenie na plan projektu. Nic nie zleca – projekt powstaje po zatwierdzeniu."""
    problem = llm.missing(session, box, brand.id, ["producer"])
    if problem:
        raise HTTPException(409, problem)
    try:
        with request.app.state.http() as http:
            producer, _ = llm.brain_for(session, box, http, brand.id, "producer", light=True)
            return ster.plan(session, brand, data.text.strip(), producer, datetime.now().astimezone())
    except AIError as error:
        raise HTTPException(422, str(error)) from error
