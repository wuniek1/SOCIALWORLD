"""Katalogi potrzebne interfejsowi: kroki, opcje marki, agenci, skille, integracje."""

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from studio import __version__
from studio.catalog import first_wave
from studio.catalog.agents import AGENTS, COLLABORATION, COLLABORATIVE, GROUPS, MODEL_CHOICES
from studio.catalog.fonts import FONTS, font_file
from studio.catalog.integrations import CATEGORIES, PROVIDERS
from studio.catalog.layouts import LAYOUTS
from studio.catalog.process import FORMATS, LANGUAGES, PLATFORM_DATA, PLATFORMS, STEPS, TONES
from studio.services.team import starter_agents

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


def _agent(agent) -> dict:
    data = asdict(agent)
    data["formats"] = sorted(agent.formats)
    return data


@router.get("")
def catalog() -> dict:
    return {
        "version": __version__,
        "steps": [asdict(step) for step in STEPS],
        "platforms": [asdict(option) for option in PLATFORMS],
        "platform_data": [asdict(item) for item in PLATFORM_DATA],
        "formats": [asdict(option) for option in FORMATS],
        "languages": [asdict(option) for option in LANGUAGES],
        "tones": [asdict(option) for option in TONES],
        "groups": [asdict(group) for group in GROUPS],
        "agents": [_agent(agent) for agent in AGENTS],
        "collaboration": COLLABORATION,
        "collaborative": sorted(COLLABORATIVE),
        "models": MODEL_CHOICES,
        "providers": [asdict(provider) for provider in PROVIDERS],
        "provider_categories": CATEGORIES,
        "fonts": list(FONTS),
        "layouts": [{"key": key, "name": layout.label, "hint": layout.description} for key, layout in LAYOUTS.items()],
        "first_wave": {"name": first_wave.NAME, "motto": first_wave.MOTTO, "cost_usd": first_wave.COST_USD,
                       "feelings": [asdict(option) for option in first_wave.FEELINGS],
                       "max_feelings": first_wave.MAX_FEELINGS},
    }


@router.get("/starter-team")
def starter_team(formats: str = "") -> list[str]:
    return [agent.key for agent in starter_agents([key for key in formats.split(",") if key])]


@router.get("/fonts/{name}/{role}")
def font(name: str, role: Literal["heading", "body"]) -> FileResponse:
    """Plik fontu z listy: przeglądarka pokazuje ten sam krój, którego Studio używa w grafikach."""
    path = font_file(name, role)
    if not path:
        raise HTTPException(404, "Nie ma takiego fontu.")
    return FileResponse(path, media_type="font/ttf", headers={"Cache-Control": "max-age=604800"})
