"""Który model pracuje dla agenta: ustawienie „Model” w Zespole (Automatycznie, Claude, GPT).

„Automatycznie” to Claude, z wyjątkiem Kontroli jakości: gdy OpenAI jest podłączony, kontrolę robi GPT
z wyszukiwaniem w sieci. Inny model niż autor szkicu łatwiej wyłapuje błędy, a wyszukiwanie sprawdza fakty.
"""

from collections.abc import Callable
from typing import Protocol, TypeVar

import httpx
from sqlmodel import Session

from studio.services.ai import AIError, Completion
from studio.services.claude import ART_MODEL, LIGHT_MODEL, ClaudeClient
from studio.services.claude import MODEL as CLAUDE_MODEL
from studio.services.credentials import connected_secret
from studio.services.openai import OpenAIClient
from studio.services.prompts import agent_of, member_of
from studio.services.secrets import SecretBox

T = TypeVar("T")
AUTO_GPT = {"quality_control"}
NAMES = {"anthropic": "Claude", "openai": "GPT"}


class Brain(Protocol):
    def complete(self, system: str, prompt: str, max_searches: int = 0, country: str = "") -> Completion: ...

    def structured(self, system: str, prompt: str, tool_name: str, description: str, schema: dict,
                   parse: Callable[[dict], T], web_search: bool = False,
                   images: list[bytes | str] | None = None) -> tuple[T, Completion]: ...


def provider_for(session: Session, box: SecretBox, brand_id: str, agent_key: str) -> str:
    member = member_of(session, brand_id, agent_key)
    choice = member.model if member else "auto"
    if choice == "gpt":
        return "openai"
    if choice == "auto" and agent_key in AUTO_GPT and connected_secret(session, box, "openai"):
        return "openai"
    return "anthropic"


def missing(session: Session, box: SecretBox, brand_id: str, agent_keys: list[str]) -> str | None:
    """Komunikat, gdy któremuś z agentów brakuje podłączonego modelu; None, gdy wszyscy mogą pracować."""
    for agent_key in agent_keys:
        provider = provider_for(session, box, brand_id, agent_key)
        if connected_secret(session, box, provider) is None:
            name = agent_of(member_of(session, brand_id, agent_key), agent_key).name
            if provider == "openai":
                return f"{name} ma ustawiony model GPT. Podłącz OpenAI w Integracjach albo zmień model w Zespole."
            return f"Podłącz Claude w Integracjach, żeby {name} mógł pracować."
    return None


def brain_for(session: Session, box: SecretBox, http: httpx.Client, brand_id: str, agent_key: str,
              light: bool = False, art: bool = False, long: bool = False) -> tuple[Brain, str]:
    """Klient modelu dla agenta i nazwa modelu do pokazania na ekranie. light: prosta praca bez twórczości
    (np. przepisanie gotowego researchu na formularz) idzie do tańszego modelu Claude.
    art: projektowanie, w którym liczy się jakość (logo), idzie do najmocniejszego i dłużej myśli.
    long: długa lektura z dużym formularzem (materiały marki) dostaje więcej czasu i miejsca na odpowiedź."""
    provider = provider_for(session, box, brand_id, agent_key)
    secret = connected_secret(session, box, provider)
    if secret is None:
        raise AIError(missing(session, box, brand_id, [agent_key]) or "Brak podłączonego modelu.")
    if provider == "openai":
        client = OpenAIClient(secret, http)
    elif art:
        client = ClaudeClient(secret, http, ART_MODEL, effort="high")
    elif long:
        client = ClaudeClient(secret, http, effort="medium")
    else:
        client = ClaudeClient(secret, http, LIGHT_MODEL if light else CLAUDE_MODEL)
    return client, NAMES[provider]
