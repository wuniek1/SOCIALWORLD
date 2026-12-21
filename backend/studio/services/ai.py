"""Wspólne elementy klientów modeli AI (Claude, GPT): wynik wywołania, błędy, odczyt JSON z tekstu."""

import json
from dataclasses import dataclass

from annotated_types import MaxLen
from pydantic import BaseModel, ValidationError, model_validator


class AIError(Exception):
    """Błąd z komunikatem dla użytkownika i szczegółami do diagnozy (bez klucza API)."""

    def __init__(self, message: str, diagnostics: str = ""):
        super().__init__(message)
        self.diagnostics = diagnostics


@dataclass(frozen=True)
class Completion:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    web_searches: int
    provider: str = "anthropic"
    cache_read: int = 0  # tokeny wejścia z pamięci podręcznej dostawcy (znacznie tańsze)
    cache_write: int = 0  # tokeny zapisane do pamięci podręcznej (Claude: nieco drożej niż zwykłe wejście)


class StructuredError(AIError):
    """Model nie wypełnił poprawnie formularza; zawiera zużycie i surową odpowiedź do diagnozy."""

    def __init__(self, message: str, completion: Completion):
        super().__init__(message, completion.text)
        self.completion = completion


MAX_FORM_ATTEMPTS = 3


def short_errors(error: Exception) -> str:
    """Krótki opis błędów sprawdzenia formularza, do odesłania modelowi i do komunikatu."""
    if isinstance(error, ValidationError):
        return "; ".join(f"{'.'.join(map(str, item['loc'])) or 'formularz'}: {item['msg']}"
                         for item in error.errors()[:3])
    return str(error)


def first_json(text: str, kind: type = dict):
    """Pierwszy kompletny obiekt (dict) albo lista (list) JSON w tekście, inaczej None."""
    decoder = json.JSONDecoder()
    opener = "{" if kind is dict else "["
    for start in (i for i, char in enumerate(text) if char == opener):
        try:
            value, _ = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            continue
        if isinstance(value, kind):
            return value
    return None


def tool_schema(model) -> dict:
    """Schemat JSON modelu Pydantic bez odwołań $ref, do opisu narzędzia (formularza) dla modelu AI."""
    schema = model.model_json_schema()
    definitions = schema.get("$defs", {})

    def resolve(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return resolve(definitions[node["$ref"].rsplit("/", 1)[-1]])
            return {key: resolve(value) for key, value in node.items() if key != "$defs"}
        if isinstance(node, list):
            return [resolve(item) for item in node]
        return node

    return resolve(schema)


def text(value, limit: int, default: str = "") -> str:
    """Tekst od modelu AI uporządkowany do limitu: bez odrzucania za kilka znaków za dużo."""
    cleaned = " ".join(str(value).split()) if value is not None else ""
    if not cleaned:
        return default
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"


def rating(value, default: int = 50) -> int:
    """Ocena 0–100 od modelu AI: liczba, tekst albo ułamek zamieniony na liczbę całkowitą w zakresie."""
    try:
        number = float(str(value).replace(",", ".").rstrip("%"))
    except (TypeError, ValueError):
        return default
    if 0 < number <= 1 and "." in str(value):
        number *= 100
    return max(0, min(100, round(number)))


class Tolerant(BaseModel):
    """Formularz od modelu AI, który skraca za długie teksty do limitu, zamiast odrzucać całą odpowiedź."""

    @model_validator(mode="before")
    @classmethod
    def _clip_texts(cls, data):
        if not isinstance(data, dict):
            return data
        tidy = dict(data)
        for name, field in cls.model_fields.items():
            limit = next((item.max_length for item in field.metadata if isinstance(item, MaxLen)), None)
            if limit and isinstance(tidy.get(name), str):
                tidy[name] = text(tidy[name], limit)
        return tidy
