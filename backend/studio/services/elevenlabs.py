"""Klient ElevenLabs: polski lektor z czasami liter (do napisów) i muzyka instrumentalna z licencją."""

import base64
import binascii

import httpx

from studio.services import connections
from studio.services.ai import AIError

API = "https://api.elevenlabs.io/v1"
VOICE_MODEL = "eleven_multilingual_v2"
MUSIC_MODEL = "music_v2_5"


PAID_PLAN = "paid_plan_required"


class ElevenLabsError(AIError):
    """Błąd ElevenLabs z komunikatem dla użytkownika; code to kod błędu dostawcy (np. paid_plan_required)."""

    def __init__(self, message: str, diagnostics: str = "", code: str = ""):
        super().__init__(message, diagnostics)
        self.code = code


def _explain(response: httpx.Response) -> str:
    code, message = connections.reason(response)
    if code == PAID_PLAN:
        return "Ta usługa ElevenLabs (np. muzyka) wymaga płatnego planu ElevenLabs."
    if response.status_code == 401 or code in {"invalid_api_key", "missing_permissions"}:
        return "ElevenLabs odrzucił klucz albo klucz nie ma potrzebnych uprawnień (Text to Speech, Voices, Music)."
    if response.status_code in (402, 403):
        return "Za mało środków albo znaków na koncie ElevenLabs. Doładuj konto albo zmień plan."
    if response.status_code == 429:
        return "ElevenLabs chwilowo ogranicza zapytania. Spróbuj za chwilę."
    if response.status_code >= 500:
        return "ElevenLabs jest chwilowo niedostępny. Spróbuj za chwilę."
    return f"ElevenLabs odrzucił zapytanie (kod {response.status_code}){': ' + message if message else '.'}"


class ElevenLabsClient:
    def __init__(self, key: str, http: httpx.Client):
        self._headers = {"xi-api-key": key}
        self._http = http

    def _post(self, path: str, body: dict, params: dict | None = None) -> httpx.Response:
        try:
            response = self._http.post(f"{API}/{path}", json=body, params=params, headers=self._headers,
                                       timeout=httpx.Timeout(300.0))
        except httpx.HTTPError as error:
            raise ElevenLabsError("Brak połączenia z ElevenLabs. Sprawdź internet.") from error
        if not response.is_success:
            raise ElevenLabsError(_explain(response), f"POST {path}\nstatus: {response.status_code}\n"
                                                      f"odpowiedź API: {response.text[:2000]}",
                                  connections.reason(response)[0])
        return response

    def voices(self) -> list[dict]:
        try:
            response = self._http.get(f"{API}/voices", headers=self._headers, timeout=httpx.Timeout(30.0))
        except httpx.HTTPError as error:
            raise ElevenLabsError("Brak połączenia z ElevenLabs. Sprawdź internet.") from error
        if not response.is_success:
            raise ElevenLabsError(_explain(response))
        return [{"id": voice["voice_id"], "name": voice.get("name", voice["voice_id"]),
                 "description": ", ".join(str(v) for v in (voice.get("labels") or {}).values())}
                for voice in response.json().get("voices", [])]

    def speak(self, text: str, voice_id: str, settings: dict | None = None) -> tuple[bytes, dict]:
        """Lektor MP3 i czasy liter: alignment ma klucze characters, character_start_times_seconds i *_end_*.
        settings to voice_settings marki (stabilność, ekspresja, tempo); bez nich głos ma swoje ustawienia."""
        request = {"text": text, "model_id": VOICE_MODEL}
        if settings:
            request["voice_settings"] = settings
        body = self._post(f"text-to-speech/{voice_id}/with-timestamps", request).json()
        try:
            audio = base64.b64decode(body["audio_base64"], validate=True)
            alignment = body["alignment"]
        except (KeyError, TypeError, binascii.Error) as error:
            raise ElevenLabsError("ElevenLabs nie zwrócił nagrania lektora.", str(body)[:2000]) from error
        return audio, alignment

    def music(self, prompt: str, seconds: float) -> bytes:
        milliseconds = max(3000, min(600_000, round(seconds * 1000)))
        return self._post("music", {"prompt": prompt, "music_length_ms": milliseconds, "force_instrumental": True,
                                    "model_id": MUSIC_MODEL}).content
