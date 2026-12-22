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
    if provider == "recraft":
        return httpx.Request("GET", "https://external.api.recraft.ai/v1/users/me", headers={"Authorization": f"Bearer {secret}"})
    if provider == "apify":
        return httpx.Request("GET", "https://api.apify.com/v2/users/me",
                             headers={"Authorization": f"Bearer {secret}"})
    if provider == "zernio":
        return httpx.Request("GET", "https://api.zernio.com/v2/profiles", params={"limit": 1},
                             headers={"Authorization": f"Bearer {secret}"})
    raise ValueError(f"Brak testu dla: {provider}")


REJECTED = "Klucz został odrzucony. Sprawdź, czy jest skopiowany w całości i aktywny."


def reason(response: httpx.Response) -> tuple[str, str]:
    """Kod i opis błędu z odpowiedzi dostawcy (detail lub error), bez treści zapytania."""
    try:
        body = response.json()
    except ValueError:
        return "", ""
    detail = body.get("detail") or body.get("error") if isinstance(body, dict) else None
    if isinstance(detail, dict):
        return str(detail.get("code") or detail.get("status") or ""), str(detail.get("message") or "")[:300]
    return "", str(detail or "")[:300]


def _explain(provider: str, response: httpx.Response) -> str:
    status = response.status_code
    code, message = reason(response)
    if provider == "elevenlabs" and code == "missing_permissions":
        return ("Klucz ElevenLabs nie ma potrzebnych uprawnień. W ElevenLabs (Developers → API Keys) edytuj klucz "
                "i włącz: Text to Speech, Voices (odczyt) i Music, albo utwórz klucz bez ograniczeń.")
    if status in (401, 403) or code in {"invalid_api_key", "unauthorized"}:
        return REJECTED
    if status == 429:
        return "Dostawca chwilowo ogranicza zapytania. Spróbuj za kilka minut."
    if status >= 500:
        return "Serwer dostawcy ma problem. Spróbuj później."
    return f"Dostawca odrzucił klucz (kod {status}){': ' + message if message else '.'}"


def check(provider: str, secret: str, client: httpx.Client | None = None) -> CheckResult:
    request = _request(provider, secret)
    try:
        with client or httpx.Client(timeout=TIMEOUT) as http:
            response = http.send(request)
    except httpx.HTTPError:
        return CheckResult(False, "Brak połączenia z dostawcą. Sprawdź internet.")
    if response.is_success or (provider == "higgsfield" and response.status_code == 404):
        return CheckResult(True, "Połączono.")
    return CheckResult(False, _explain(provider, response))
