"""Klient API Claude z wyszukiwaniem w sieci (narzędzie serwerowe web_search)."""

import httpx

API = "https://api.anthropic.com/v1/messages"
MODEL = "claude-sonnet-5-5"
MAX_CONTINUATIONS = 3


class ClaudeError(Exception):
    """Błąd z komunikatem, który można pokazać użytkownikowi."""


def _explain(response: httpx.Response) -> str:
    if response.status_code in (401, 403):
        return "Claude odrzucił klucz. Sprawdź go w Integracjach."
    if response.status_code == 429:
        return "Claude chwilowo ogranicza zapytania. Spróbuj za kilka minut."
    if response.status_code == 529 or response.status_code >= 500:
        return "Claude jest chwilowo przeciążony. Spróbuj za chwilę."
    return f"Claude odpowiedział błędem (kod {response.status_code})."


class ClaudeClient:
    def __init__(self, api_key: str, http: httpx.Client, model: str = MODEL):
        self._key = api_key
        self._http = http
        self._model = model

    def research(self, prompt: str, max_searches: int = 5, country: str = "") -> str:
        """Zadanie z wyszukiwaniem w sieci. Zwraca końcowy tekst odpowiedzi."""
        tool = {"type": "web_search_20250305", "name": "web_search", "max_uses": max_searches}
        if country:
            tool["user_location"] = {"type": "approximate", "country": country}
        messages = [{"role": "user", "content": prompt}]
        for _ in range(MAX_CONTINUATIONS):
            body = self._send({"model": self._model, "max_tokens": 8000, "messages": messages, "tools": [tool]})
            if body.get("stop_reason") != "pause_turn":
                return "".join(block.get("text", "") for block in body["content"] if block["type"] == "text")
            messages = [*messages, {"role": "assistant", "content": body["content"]}]
        raise ClaudeError("Wyszukiwanie trwało zbyt długo. Spróbuj z mniejszą liczbą fraz.")

    def _send(self, payload: dict) -> dict:
        try:
            response = self._http.post(API, json=payload, timeout=httpx.Timeout(180.0),
                                       headers={"x-api-key": self._key, "anthropic-version": "2023-06-01"})
        except httpx.HTTPError as error:
            raise ClaudeError("Brak połączenia z Claude. Sprawdź internet.") from error
        if not response.is_success:
            raise ClaudeError(_explain(response))
        return response.json()
