"""Katalogi potrzebne interfejsowi: kroki, opcje marki, agenci, skille, integracje."""

from dataclasses import asdict

from fastapi import APIRouter

from studio import __version__

from studio.catalog.agents import AGENTS, COLLABORATION, GROUPS, MODEL_CHOICES
from studio.catalog.integrations import CATEGORIES, PROVIDERS
from studio.catalog.process import FORMATS, LANGUAGES, PLATFORM_DATA, PLATFORMS, STEPS, TONES
from studio.catalog.skills import SKILLS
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
        "skills": [asdict(skill) for skill in SKILLS],
        "collaboration": COLLABORATION,
        "models": MODEL_CHOICES,
        "providers": [asdict(provider) for provider in PROVIDERS],
        "provider_categories": CATEGORIES,
    }


@router.get("/starter-team")
def starter_team(formats: str = "") -> list[str]:
    return [agent.key for agent in starter_agents([key for key in formats.split(",") if key])]
