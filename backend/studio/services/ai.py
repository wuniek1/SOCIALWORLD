"""Wspólne elementy klientów modeli AI (Claude, GPT): wynik wywołania, błędy, odczyt JSON z tekstu."""

import json
from dataclasses import dataclass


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
