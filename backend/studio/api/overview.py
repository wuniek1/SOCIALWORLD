"""Przypływ: przegląd marki i strumień zmian (SSE), który odświeża falę, kalendarz i powiadomienia."""

import asyncio
from datetime import date, datetime

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlmodel import Session, func, select

from studio.api.deps import BrandDep, SessionDep
from studio.models import Brand, Notification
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
    engine = request.app.state.engine
    if not await run_in_threadpool(state_of, engine, brand_id):
        raise HTTPException(404, "Nie znaleziono marki.")

    async def events():
        last, quiet = None, 0.0
        while not await request.is_disconnected():
            current = await run_in_threadpool(state_of, engine, brand_id)
            if current != last:
                last, quiet = current, 0.0
                yield f"event: change\ndata: {current}\n\n"
            elif quiet >= KEEPALIVE_SECONDS:
                quiet = 0.0
                yield ": ping\n\n"
            await asyncio.sleep(CHECK_SECONDS)
            quiet += CHECK_SECONDS

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
