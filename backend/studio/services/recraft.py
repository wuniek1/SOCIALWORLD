"""Klient Recraft: znak od razu jako wektor SVG w podanych kolorach."""

import base64
import binascii

import httpx

from studio.services.ai import AIError
from studio.services.colors import WHITE, rgb

API = "https://external.api.recraft.ai/v1/images/generations"
MODEL = "recraftv4_1_vector"
CREDITS_PER_USD = 1000


class RecraftError(AIError):
    """Błąd API Recraft."""


def _explain(response: httpx.Response) -> str:
    if response.status_code == 401:
        return "Recraft odrzucił klucz. Sprawdź go w Integracjach."
    if response.status_code in (402, 403):
        return "Za mało środków na koncie Recraft. Doładuj saldo API i spróbuj ponownie."
    if response.status_code == 429:
        return "Recraft chwilowo ogranicza zapytania. Spróbuj za chwilę."
    if response.status_code >= 500:
        return "Recraft jest chwilowo niedostępny. Spróbuj za chwilę."
    return f"Recraft odrzucił zapytanie (kod {response.status_code})."


class RecraftClient:
    def __init__(self, key: str, http: httpx.Client):
        self._headers = {"Authorization": f"Bearer {key}"}
        self._http = http

    def vector(self, prompt: str, colors: list[str]) -> tuple[str, float]:
        """Rysunek SVG i jego koszt w USD."""
        payload = {"model": MODEL, "prompt": prompt, "size": "1:1", "n": 1, "response_format": "b64_json",
                   "controls": {"colors": [{"rgb": list(rgb(color))} for color in dict.fromkeys(colors)],
                                "background_color": {"rgb": list(rgb(WHITE))}}}
        try:
            response = self._http.post(API, json=payload, headers=self._headers, timeout=httpx.Timeout(300.0))
        except httpx.HTTPError as error:
            raise RecraftError("Brak połączenia z Recraft. Sprawdź internet.") from error
        if not response.is_success:
            raise RecraftError(_explain(response), f"model: {MODEL}\nstatus: {response.status_code}\n"
                                                   f"odpowiedź API: {response.text[:2000]}")
        try:
            body = response.json()
            svg = base64.b64decode(body["data"][0]["b64_json"], validate=True).decode()
        except (ValueError, KeyError, IndexError, TypeError, binascii.Error) as error:
            raise RecraftError("Recraft nie zwrócił rysunku. Spróbuj ponownie.", response.text[:2000]) from error
        return svg, body.get("credits", 0) / CREDITS_PER_USD
