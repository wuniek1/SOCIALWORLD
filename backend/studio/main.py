"""Punkt wejścia: składa API i serwuje zbudowany interfejs."""

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from studio import __version__
from studio.api import brands, catalog, integrations, memory, team
from studio.config import Settings, load_settings
from studio.db import make_engine, session_factory
from studio.services.secrets import SecretBox


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="AI Brand Studio", version=__version__)
    engine = make_engine(settings.database_url)
    app.state.get_session = session_factory(engine)
    app.state.secret_box = SecretBox(settings.secret_key_file)

    for module in (catalog, brands, team, memory, integrations):
        app.include_router(module.router)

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
        return FileResponse(index)
