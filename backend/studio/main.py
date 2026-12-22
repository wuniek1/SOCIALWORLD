"""Punkt wejścia: składa API i serwuje zbudowany interfejs."""

import asyncio

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from studio import __version__
from studio.api import (
    audience,
    avatars,
    brand_guide,
    branding,
    brands,
    catalog,
    channels,
    connect,
    costs,
    discovery,
    first_wave,
    integrations,
    logo,
    media,
    memory,
    notifications,
    overview,
    portable,
    production,
    publishing,
    reports,
    skills,
    team,
    topics,
    welcome,
)
from studio.config import Settings, load_settings
from studio.db import make_engine, session_factory
from studio.security import Guard
from studio.services import delivery, lessons, refresh_jobs, topic_jobs
from studio.services import publishing as publishing_service
from studio.services.costs import BudgetExceeded
from studio.services.jobs import JobContext, start_scheduler
from studio.services.secrets import SecretBox


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    # Bez /docs i /openapi.json: mniej do zwiedzania dla obcych; API opisują testy i kod.
    app = FastAPI(title="DËNËGA", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    engine = make_engine(settings.database_url)
    app.state.engine = engine
    app.state.stopping = asyncio.Event()  # zamykanie Studia kończy otwarte strumienie zmian
    app.state.get_session = session_factory(engine)
    app.state.secret_box = SecretBox(settings.secret_key_file)
    app.state.http = lambda: httpx.Client(timeout=httpx.Timeout(15.0))
    app.state.jobs = JobContext(engine, app.state.secret_box, lambda: app.state.http(), settings.data_dir)
    if settings.scheduler:
        start_scheduler(app.state.jobs, [lessons.check_due, topic_jobs.check_due, refresh_jobs.check_due,
                                         publishing_service.check_due, delivery.check])
    app.add_middleware(Guard, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts))

    routers = (audience, avatars, brand_guide, catalog, brands, branding, team, memory, integrations, channels, connect, discovery, first_wave, reports, topics, costs, media, portable, skills, notifications, overview, production, publishing, welcome, logo)
    for module in routers:
        app.include_router(module.router)

    @app.exception_handler(BudgetExceeded)
    def budget_exceeded(_request: Request, error: BudgetExceeded) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(error)})

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__}

    _serve_frontend(app, settings)
    return app


def _serve_frontend(app: FastAPI, settings: Settings) -> None:
    index = settings.frontend_dir / "index.html"
    if not index.exists():
        return
    app.mount("/assets", StaticFiles(directory=settings.frontend_dir / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise HTTPException(404, "Nie ma takiego adresu API.")
        # Bez pamięci przeglądarki: po aktualizacji od razu widać nową wersję, a bez serwera nie otwiera się stary ekran.
        return FileResponse(index, headers={"Cache-Control": "no-store"})
