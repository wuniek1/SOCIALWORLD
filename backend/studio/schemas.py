"""Dane przyjmowane przez API, sprawdzane zanim trafią do bazy."""

import re

from pydantic import BaseModel, Field, field_validator

from studio.catalog.agents import COLLABORATION, MODEL_CHOICES, OWN_TASKS
from studio.catalog.process import FORMAT_KEYS, LANGUAGE_KEYS, PLATFORM_KEYS, TONE_KEYS

HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
COLOR_KEYS = {"primary", "secondary", "accent"}


def _only_known(values: list[str], known: set[str], label: str) -> list[str]:
    unknown = [value for value in values if value not in known]
    if unknown:
        raise ValueError(f"Nieznane {label}: {', '.join(unknown)}")
    return list(dict.fromkeys(values))


class BrandIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    niche: str = Field(min_length=3, max_length=600)
    audience: str = Field(default="", max_length=300)
    market: str = Field(default="Polska", max_length=80)
    language: str = "pl"
    tone: str = "warm"
    voice_do: str = Field(default="", max_length=1500)
    voice_avoid: str = Field(default="", max_length=1500)
    colors: dict[str, str] = Field(default_factory=dict)
    platforms: list[str] = Field(min_length=1)
    formats: list[str] = Field(min_length=1)

    @field_validator("name", "niche", "audience", "market", "voice_do", "voice_avoid")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()

    @field_validator("language")
    @classmethod
    def _language(cls, value: str) -> str:
        if value not in LANGUAGE_KEYS:
            raise ValueError("Nieznany język")
        return value

    @field_validator("tone")
    @classmethod
    def _tone(cls, value: str) -> str:
        if value not in TONE_KEYS:
            raise ValueError("Nieznany ton")
        return value

    @field_validator("colors")
    @classmethod
    def _colors(cls, value: dict[str, str]) -> dict[str, str]:
        for key, color in value.items():
            if key not in COLOR_KEYS or not HEX_COLOR.match(color):
                raise ValueError("Kolor musi mieć postać #RRGGBB")
        return value

    @field_validator("platforms")
    @classmethod
    def _platforms(cls, value: list[str]) -> list[str]:
        return _only_known(value, PLATFORM_KEYS, "platformy")

    @field_validator("formats")
    @classmethod
    def _formats(cls, value: list[str]) -> list[str]:
        return _only_known(value, FORMAT_KEYS, "formaty")


class AccountIn(BaseModel):
    platform: str
    address: str = Field(min_length=2, max_length=300)

    @field_validator("platform")
    @classmethod
    def _platform(cls, value: str) -> str:
        if value not in PLATFORM_KEYS:
            raise ValueError("Nieznany serwis")
        return value


class NewBrandIn(BrandIn):
    """Marka z kreatora: opcjonalnie od razu z linkami do własnych kont."""

    accounts: list[AccountIn] = Field(default_factory=list, max_length=10)


class TeamMemberUpdate(BaseModel):
    enabled: bool | None = None
    model: str | None = None
    collaboration: str | None = None
    skills: list[str] | None = None
    instructions: str | None = Field(default=None, max_length=4000)

    @field_validator("model")
    @classmethod
    def _model(cls, value: str | None) -> str | None:
        if value is not None and value not in MODEL_CHOICES:
            raise ValueError("Nieznany model")
        return value

    @field_validator("collaboration")
    @classmethod
    def _collaboration(cls, value: str | None) -> str | None:
        if value is not None and value not in COLLABORATION:
            raise ValueError("Nieznany tryb współpracy")
        return value



class MemoryIn(BaseModel):
    kind: str = Field(pattern="^(rule|example|insight|liked|disliked)$")
    text: str = Field(min_length=3, max_length=2000)
    reason: str = Field(default="", max_length=300)


class MemoryUpdate(BaseModel):
    status: str = Field(pattern="^(active|off|rejected)$")


class CredentialIn(BaseModel):
    secret: str = Field(min_length=8, max_length=500)

    @field_validator("secret")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class OwnAgentIn(BaseModel):
    """Własny agent marki: kim jest, jak pracuje i czy pisze szkice, czy je sprawdza."""

    name: str = Field(min_length=2, max_length=60)
    duty: str = Field(min_length=5, max_length=200)
    task: str
    instructions: str = Field(min_length=20, max_length=4000)

    @field_validator("name", "duty", "instructions", mode="before")
    @classmethod
    def _stripped(cls, value: str) -> str:
        return str(value or "").strip()

    @field_validator("task")
    @classmethod
    def _task(cls, value: str) -> str:
        if value not in OWN_TASKS:
            raise ValueError("Nieznane zadanie")
        return value
