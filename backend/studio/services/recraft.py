"""Klient Recraft: znaki od razu jako wektory SVG w podanych kolorach."""

import base64
import binascii

import httpx

from studio.services.ai import AIError
from studio.services.colors import WHITE, rgb

API = "https://external.api.recraft.ai/v1"
MODEL = "recraftv4_1_vector"
CREDITS_PER_USD = 1000
VECTOR_USD = 0.08  # jeden znak z MODEL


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

    def balance(self) -> float:
        """Saldo API w USD. Sprawdzenie jest bezpłatne."""
        body = self._answer("GET", "/users/me")
        return body.get("credits", 0) / CREDITS_PER_USD

    def vectors(self, prompt: str, colors: list[str], count: int) -> tuple[list[str], float]:
        """Kilka wersji rysunku SVG z jednego opisu i ich łączny koszt w USD."""
        payload = {"model": MODEL, "prompt": prompt, "size": "1:1", "n": count, "response_format": "b64_json",
                   "controls": {"colors": [{"rgb": list(rgb(color))} for color in dict.fromkeys(colors)],
                                "background_color": {"rgb": list(rgb(WHITE))}}}
        body = self._answer("POST", "/images/generations", payload)
        try:
            drawings = [base64.b64decode(item["b64_json"], validate=True).decode() for item in body["data"]]
        except (ValueError, KeyError, TypeError, binascii.Error) as error:
            raise RecraftError("Recraft nie zwrócił rysunku. Spróbuj ponownie.", str(body)[:2000]) from error
        return drawings, body.get("credits", 0) / CREDITS_PER_USD

    def _answer(self, method: str, path: str, payload: dict | None = None) -> dict:
        try:
            response = self._http.request(method, API + path, json=payload, headers=self._headers, timeout=httpx.Timeout(300.0))
        except httpx.HTTPError as error:
            raise RecraftError("Brak połączenia z Recraft. Sprawdź internet.") from error
        if not response.is_success:
            raise RecraftError(_explain(response), f"model: {MODEL}\nstatus: {response.status_code}\n"
                                                   f"odpowiedź API: {response.text[:2000]}")
        try:
            return response.json()
        except ValueError as error:
            raise RecraftError("Recraft odpowiedział w nieznany sposób. Spróbuj ponownie.", response.text[:2000]) from error
