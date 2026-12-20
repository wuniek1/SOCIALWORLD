"""Klient API Claude z wyszukiwaniem w sieci (narzędzie serwerowe web_search)."""

import json
from dataclasses import dataclass

import httpx

API = "https://api.anthropic.com/v1/messages"
MODEL = "claude-sonnet-5-5"
MAX_CONTINUATIONS = 3


class ClaudeError(Exception):
    """Błąd z komunikatem dla użytkownika i szczegółami do diagnozy (bez klucza API)."""

    def __init__(self, message: str, diagnostics: str = ""):
        super().__init__(message)
        self.diagnostics = diagnostics


class StructuredError(ClaudeError):
    """Odpowiedź bez wypełnionego formularza; zawiera zużycie i surową odpowiedź do diagnozy."""

    def __init__(self, message: str, completion: "Completion"):
        super().__init__(message, completion.text)
        self.completion = completion


@dataclass(frozen=True)
class Completion:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    web_searches: int


def _json_object(text: str) -> dict | None:
    """Pierwszy kompletny obiekt JSON w tekście albo None."""
    decoder = json.JSONDecoder()
    for start in (i for i, char in enumerate(text) if char == "{"):
        try:
            value, _ = decoder.raw_decode(text, start)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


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


class ClaudeClient:
    def __init__(self, api_key: str, http: httpx.Client, model: str = MODEL):
        self._key = api_key
        self._http = http
        self._model = model

    @property
    def model(self) -> str:
        return self._model

    def complete(self, system: str, prompt: str, max_searches: int = 0, country: str = "") -> Completion:
        """Zadanie dla agenta, opcjonalnie z wyszukiwaniem w sieci. Zwraca tekst i zużycie."""
        payload = {"model": self._model, "max_tokens": 8000, "system": system,
                   "messages": [{"role": "user", "content": prompt}]}
        if max_searches:
            tool = {"type": "web_search_20250305", "name": "web_search", "max_uses": max_searches}
            if country:
                tool["user_location"] = {"type": "approximate", "country": country}
            payload["tools"] = [tool]

        input_tokens = output_tokens = searches = 0
        for _ in range(MAX_CONTINUATIONS):
            body = self._send(payload)
            usage = body.get("usage", {})
            input_tokens += usage.get("input_tokens", 0)
            output_tokens += usage.get("output_tokens", 0)
            searches += usage.get("server_tool_use", {}).get("web_search_requests", 0)
            if body.get("stop_reason") != "pause_turn":
                text = "".join(block.get("text", "") for block in body["content"] if block["type"] == "text")
                return Completion(text, self._model, input_tokens, output_tokens, searches)
            payload = {**payload, "messages": [*payload["messages"], {"role": "assistant", "content": body["content"]}]}
        raise ClaudeError("Zadanie trwało zbyt długo. Spróbuj ponownie z mniejszym zakresem.")

    def structured(self, system: str, prompt: str, tool_name: str, description: str,
                   schema: dict) -> tuple[dict, Completion]:
        """Odpowiedź jako wywołanie narzędzia ze schematem JSON.

        Nie każdy model pozwala wymusić narzędzie (tool_choice), więc prosimy o nie w instrukcji.
        Gdy model odpowie tekstem, prosimy raz ponownie; tekst z kompletnym JSON-em też przyjmujemy.
        """
        instruction = f"Odpowiedz wyłącznie wywołaniem narzędzia {tool_name} z kompletnymi danymi, bez tekstu."
        messages = [{"role": "user", "content": f"{prompt}\n\n{instruction}"}]
        tools = [{"name": tool_name, "description": description, "input_schema": schema}]
        input_tokens = output_tokens = 0
        raw = []
        for attempt in range(2):
            body = self._send({"model": self._model, "max_tokens": 16000, "system": system,
                               "messages": messages, "tools": tools})
            usage = body.get("usage", {})
            input_tokens += usage.get("input_tokens", 0)
            output_tokens += usage.get("output_tokens", 0)
            content = body.get("content", [])
            raw.append(content)
            completion = Completion(json.dumps(raw, ensure_ascii=False), self._model, input_tokens, output_tokens, 0)
            if body.get("stop_reason") == "max_tokens":
                raise StructuredError("Odpowiedź była za długa i została ucięta.", completion)
            for block in content:
                if block.get("type") == "tool_use" and block.get("name") == tool_name:
                    return block["input"], completion
            text = "".join(block.get("text", "") for block in content if block.get("type") == "text")
            if (data := _json_object(text)) is not None:
                return data, completion
            messages = [*messages, {"role": "assistant", "content": content or [{"type": "text", "text": "…"}]},
                        {"role": "user", "content": instruction}]
        raise StructuredError("Model nie wypełnił formularza raportu.", completion)

    def _send(self, payload: dict) -> dict:
        try:
            response = self._http.post(API, json=payload, timeout=httpx.Timeout(180.0),
                                       headers={"x-api-key": self._key, "anthropic-version": "2023-06-01"})
        except httpx.HTTPError as error:
            raise ClaudeError("Brak połączenia z Claude. Sprawdź internet.") from error
        if not response.is_success:
            raise ClaudeError(_explain(response), _describe(payload, response))
        return response.json()
