"""Sprawdzanie kluczy u dostawców: jedno lekkie zapytanie, które nic nie kosztuje."""

from dataclasses import dataclass

import httpx

TIMEOUT = httpx.Timeout(10.0)
NO_REQUEST = "00000000-0000-0000-0000-000000000000"


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    message: str


def _request(provider: str, secret: str) -> httpx.Request:
    if provider == "anthropic":
        return httpx.Request("GET", "https://api.anthropic.com/v1/models",
                             headers={"x-api-key": secret, "anthropic-version": "2023-06-01"})
    if provider == "openai":
        return httpx.Request("GET", "https://api.openai.com/v1/models",
                             headers={"Authorization": f"Bearer {secret}"})
    if provider == "youtube":
        return httpx.Request("GET", "https://www.googleapis.com/youtube/v3/i18nRegions",
                             params={"part": "snippet", "key": secret})
    if provider == "higgsfield":
        # Poprawny klucz dostaje 404 dla nieistniejącego zlecenia, błędny 401. Nic nie kosztuje.
        return httpx.Request("GET", f"https://api.higgsfield.ai/requests/{NO_REQUEST}/status",
                             headers={"Authorization": f"Key {secret}"})
    if provider == "elevenlabs":
        return httpx.Request("GET", "https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": secret})
    if provider == "apify":
        return httpx.Request("GET", "https://api.apify.com/v2/users/me",
                             headers={"Authorization": f"Bearer {secret}"})
    raise ValueError(f"Brak testu dla: {provider}")


def _explain(status: int) -> str:
    if status in (401, 403):
        return "Klucz został odrzucony. Sprawdź, czy jest skopiowany w całości i aktywny."
    if status == 429:
        return "Dostawca chwilowo ogranicza zapytania. Spróbuj za kilka minut."
    if status >= 500:
        return "Serwer dostawcy ma problem. Spróbuj później."
    return f"Nieoczekiwana odpowiedź dostawcy (kod {status})."


def check(provider: str, secret: str, client: httpx.Client | None = None) -> CheckResult:
    request = _request(provider, secret)
    try:
        with client or httpx.Client(timeout=TIMEOUT) as http:
            response = http.send(request)
    except httpx.HTTPError:
        return CheckResult(False, "Brak połączenia z dostawcą. Sprawdź internet.")
    if response.is_success or (provider == "higgsfield" and response.status_code == 404):
        return CheckResult(True, "Połączono.")
    return CheckResult(False, _explain(response.status_code))
