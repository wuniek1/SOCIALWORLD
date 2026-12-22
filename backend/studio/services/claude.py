"""Klient API Claude z wyszukiwaniem w sieci (narzędzie serwerowe web_search)."""

import base64
import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

import httpx
from pydantic import ValidationError

from studio.services.ai import MAX_FORM_ATTEMPTS, AIError, Completion, StructuredError, first_json, short_errors

API = "https://api.anthropic.com/v1/messages"
MODEL = "claude-sonnet-5-5"
ART_MODEL = "claude-opus-5-6"  # projektowanie: logo, gdzie jakość jest ważniejsza niż cena
LIGHT_MODEL = "claude-haiku-5-5"  # prosta praca bez twórczości: ok. 20 razy taniej niż Sonnet
DEEP_TOKENS = 32_000  # limit odpowiedzi razem z myśleniem
MAX_CONTINUATIONS = 3
T = TypeVar("T")


class ClaudeError(AIError):
    """Błąd API Claude."""


def _api_message(response: httpx.Response) -> str:
    try:
        return str(response.json().get("error", {}).get("message", "")).strip()
    except ValueError:
        return ""


def _explain(response: httpx.Response) -> str:
    if response.status_code in (401, 403):
        return "Claude odrzucił klucz. Sprawdź go w Integracjach."
    if response.status_code == 429:
        return "Claude chwilowo ogranicza zapytania. Spróbuj za kilka minut."
    if response.status_code == 529 or response.status_code >= 500:
        return "Claude jest chwilowo przeciążony. Spróbuj za chwilę."
    message = _api_message(response)
    return f"Claude odrzucił zapytanie (kod {response.status_code}){': ' + message if message else '.'}"


def _describe(payload: dict, response: httpx.Response) -> str:
    """Opis zapytania i odpowiedzi do pliku diagnostycznego. Bez klucza i bez treści promptu."""
    tools = [tool.get("type") or tool.get("name") for tool in payload.get("tools", [])]
    return "\n".join([
        f"model: {payload.get('model')}",
        f"max_tokens: {payload.get('max_tokens')}",
        f"narzędzia: {tools}",
        f"wymuszone narzędzie: {payload.get('tool_choice')}",
        f"rozmiar zapytania: {len(str(payload))} znaków",
        f"status: {response.status_code}",
        f"odpowiedź API: {response.text[:4000]}",
    ])


def _picture(image: bytes | str) -> dict:
    """Obraz JPEG albo podpis (tekst), który stoi przed obrazem i mówi, co to za plik i strona."""
    if isinstance(image, str):
        return {"type": "text", "text": image}
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(image).decode()}}


def _cached(system: str) -> list[dict]:
    """Instrukcje agenta (Brand DNA, skille, pamięć marki) z oznaczeniem do pamięci podręcznej: kolejne
    wywołania z tą samą instrukcją w ciągu kilku minut (formularz po researchu, poprawki) płacą za nią ułamek."""
    return [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]


@dataclass
class _Tally:
    """Zużycie z kolejnych odpowiedzi jednego zadania (kontynuacje, poprawki formularza)."""

    input_tokens: int = 0
    output_tokens: int = 0
    searches: int = 0
    cache_read: int = 0
    cache_write: int = 0

    def add(self, usage: dict, searches: bool = True) -> None:
        """searches=False: formularz idzie bez narzędzia wyszukiwania, więc nie liczymy wyszukiwań."""
        self.input_tokens += usage.get("input_tokens", 0) or 0
        self.output_tokens += usage.get("output_tokens", 0) or 0
        if searches:
            self.searches += (usage.get("server_tool_use") or {}).get("web_search_requests", 0) or 0
        self.cache_read += usage.get("cache_read_input_tokens", 0) or 0
        self.cache_write += usage.get("cache_creation_input_tokens", 0) or 0

    def completion(self, text: str, model: str) -> Completion:
        return Completion(text, model, self.input_tokens, self.output_tokens, self.searches,
                          cache_read=self.cache_read, cache_write=self.cache_write)


class ClaudeClient:
    def __init__(self, api_key: str, http: httpx.Client, model: str = MODEL, effort: str = ""):
        """effort: ile model ma myśleć przed odpowiedzią; pusty to ustawienie domyślne modelu."""
        self._key = api_key
        self._http = http
        self._model = model
        self._thinking = {"output_config": {"effort": effort}, "max_tokens": DEEP_TOKENS} if effort else {}
        self._timeout = httpx.Timeout(600.0 if effort else 180.0)

    @property
    def model(self) -> str:
        return self._model

    def complete(self, system: str, prompt: str, max_searches: int = 0, country: str = "") -> Completion:
        """Zadanie dla agenta, opcjonalnie z wyszukiwaniem w sieci. Zwraca tekst i zużycie."""
        payload = {"model": self._model, "max_tokens": 16000, "system": _cached(system),
                   "messages": [{"role": "user", "content": prompt}]}
        if max_searches:
            tool = {"type": "web_search_20250305", "name": "web_search", "max_uses": max_searches}
            if country:
                tool["user_location"] = {"type": "approximate", "country": country}
            payload["tools"] = [tool]

        tally = _Tally()
        for _ in range(MAX_CONTINUATIONS):
            body = self._send(payload)
            tally.add(body.get("usage", {}))
            if body.get("stop_reason") != "pause_turn":
                text = "".join(block.get("text", "") for block in body["content"] if block["type"] == "text")
                return tally.completion(text, self._model)
            payload = {**payload, "messages": [*payload["messages"], {"role": "assistant", "content": body["content"]}]}
        raise ClaudeError("Zadanie trwało zbyt długo. Spróbuj ponownie z mniejszym zakresem.")

    def structured(self, system: str, prompt: str, tool_name: str, description: str, schema: dict,
                   parse: Callable[[dict], T], web_search: bool = False,
                   images: list[bytes | str] | None = None) -> tuple[T, Completion]:
        """Odpowiedź jako wypełniony formularz (narzędzie ze schematem JSON), sprawdzona funkcją parse.

        Claude wypełnia formularz bez wyszukiwania w sieci (web_search dotyczy GPT); research robi complete().
        Z images Claude ogląda obrazy JPEG w podanej kolejności, z podpisami między nimi.

        Nie każdy model pozwala wymusić narzędzie, więc prosimy o nie w instrukcji. Gdy model odpowie
        tekstem albo formularz nie przejdzie sprawdzenia, odsyłamy mu błąd i prosimy o poprawkę.
        """
        instruction = (f"Odpowiedz wyłącznie jednym wywołaniem narzędzia {tool_name} z kompletnymi danymi, bez tekstu. "
                       "Nie dziel danych na kilka wywołań.")
        text = f"{prompt}\n\n{instruction}"
        messages = [{"role": "user", "content": [*map(_picture, images), {"type": "text", "text": text}] if images else text}]
        tools = [{"name": tool_name, "description": description, "input_schema": schema}]
        tally = _Tally()
        raw = []
        problem = "Model nie wypełnił formularza."
        for _ in range(MAX_FORM_ATTEMPTS):
            body = self._send({"model": self._model, "max_tokens": 16000, "system": _cached(system),
                               "messages": messages, "tools": tools, **self._thinking})
            tally.add(body.get("usage", {}), searches=False)
            content = body.get("content", [])
            raw.append(content)
            completion = tally.completion(json.dumps(raw, ensure_ascii=False, indent=1), self._model)
            if body.get("stop_reason") == "max_tokens":
                raise StructuredError("Odpowiedź była za długa i została ucięta.", completion)

            calls = [block for block in content if block.get("type") == "tool_use"]
            candidates = [call["input"] for call in calls if call.get("name") == tool_name] or [
                first_json("".join(block.get("text", "") for block in content if block.get("type") == "text"))]
            for data in (item for item in candidates if item is not None):
                try:
                    return parse(data), completion
                except (ValidationError, ValueError) as error:
                    problem = short_errors(error)
            if len(calls) > 1:
                problem = f"Wywołano formularz {len(calls)} razy. {problem}"
            # API wymaga odpowiedzi (tool_result) na każde wywołanie narzędzia z poprzedniej wiadomości.
            reply = [
                {"type": "tool_result", "tool_use_id": call["id"], "is_error": True,
                 "content": f"Formularz nie przeszedł sprawdzenia: {problem} Wywołaj {tool_name} ponownie, jeden raz, "
                            "z kompletnymi i poprawnymi danymi. Listy przekazuj jako tablice JSON obiektów, nie jako tekst."}
                for call in calls
            ] or instruction
            messages = [*messages, {"role": "assistant", "content": content or [{"type": "text", "text": "…"}]},
                        {"role": "user", "content": reply}]
        raise StructuredError(f"Model nie wypełnił poprawnie formularza: {problem}", completion)

    def _send(self, payload: dict) -> dict:
        try:
            response = self._http.post(API, json=payload, timeout=self._timeout,
                                       headers={"x-api-key": self._key, "anthropic-version": "2023-06-01"})
        except httpx.HTTPError as error:
            raise ClaudeError("Brak połączenia z Claude. Sprawdź internet.") from error
        if not response.is_success:
            raise ClaudeError(_explain(response), _describe(payload, response))
        return response.json()
