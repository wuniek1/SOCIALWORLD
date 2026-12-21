"""Klient Higgsfield API: klipy wideo AI (Kling 3.0) dla rolek.

Zlecenie jest asynchroniczne: POST na ścieżkę modelu zwraca request_id, potem odpytujemy stan aż do końca.
Płacimy tylko za udane zlecenia; koszt sprawdzamy wcześniej przez /estimate. Pliki znikają po 7 dniach,
więc Studio od razu je pobiera.
"""

import json
import random
import time

import httpx

from studio.security import public_https
from studio.services.ai import AIError

API = "https://api.higgsfield.ai"
TERMINAL = {"completed", "failed", "nsfw", "canceled"}
MAX_WAIT_SECONDS = 20 * 60
MAX_CLIP_BYTES = 500 * 1024**2
MAX_REDIRECTS = 3
ESTIMATE_KEYS = ("usd", "price_usd", "cost_usd", "price", "cost")
# Kling 3.0 według jakości z ustawień produkcji: klip z opisu albo ożywienie kadru (pierwszej klatki).
TEXT_TO_VIDEO = {"std": "kling-video/v3.0/std/text-to-video", "pro": "kling-video/v3.0/pro/text-to-video"}
IMAGE_TO_VIDEO = {"std": "kling-video/v3.0/std/image-to-video", "pro": "kling-video/v3.0/pro/image-to-video"}


class HiggsfieldError(AIError):
    """Błąd Higgsfield z komunikatem dla użytkownika."""


def _explain(response: httpx.Response) -> str:
    try:
        detail = str(response.json().get("detail", "")).strip()
    except ValueError:
        detail = ""
    if response.status_code == 401:
        return "Higgsfield odrzucił klucz. Sprawdź go w Integracjach (postać ID:SECRET)."
    if response.status_code in (402, 403) or "balance" in detail.lower() or "insufficient" in detail.lower():
        return "Za mało środków na koncie API Higgsfield. Doładuj saldo na open.higgsfield.ai."
    if response.status_code == 404:
        return "Higgsfield nie udostępnia tego modelu dla Twojego konta."
    if response.status_code == 429:
        return "Higgsfield chwilowo ogranicza liczbę zleceń. Spróbuj za chwilę."
    if response.status_code >= 500:
        return "Higgsfield jest chwilowo niedostępny. Spróbuj za chwilę."
    return f"Higgsfield odrzucił zlecenie (kod {response.status_code}){': ' + detail if detail else '.'}"


class HiggsfieldClient:
    def __init__(self, key: str, http: httpx.Client, sleep=time.sleep):
        self._headers = {"Authorization": f"Key {key}"}
        self._http = http
        self._sleep = sleep

    def _call(self, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> dict:
        try:
            response = self._http.request(method, f"{API}/{path.lstrip('/')}", json=body,
                                          headers={**self._headers, **(headers or {})}, timeout=httpx.Timeout(60.0))
        except httpx.HTTPError as error:
            raise HiggsfieldError("Brak połączenia z Higgsfield. Sprawdź internet.") from error
        if not response.is_success:
            raise HiggsfieldError(_explain(response), f"{method} {path}\nstatus: {response.status_code}\n"
                                                      f"odpowiedź API: {response.text[:2000]}")
        return response.json()

    def estimate(self, model: str, body: dict) -> tuple[float, str]:
        """Cena zlecenia w USD (0, gdy Higgsfield jej nie podał) i surowa odpowiedź do diagnostyki."""
        answer = self._call("POST", f"estimate/{model}", body)
        for key in ESTIMATE_KEYS:
            try:
                usd = float(answer.get(key) or 0)
            except (TypeError, ValueError):
                continue
            if usd > 0:
                return usd, json.dumps(answer)[:2000]
        return 0.0, json.dumps(answer)[:2000]

    def generate(self, model: str, body: dict, idempotency_key: str) -> str:
        """Zleca klip, czeka na wynik i zwraca adres pliku."""
        request = self._call("POST", model, body, {"Idempotency-Key": idempotency_key})
        request_id = request["request_id"]
        delay, waited = 2.0, 0.0
        while waited < MAX_WAIT_SECONDS:
            status = self._call("GET", f"requests/{request_id}/status")
            state = status.get("status")
            if state == "completed":
                video = status.get("video") or {}
                if not video.get("url"):
                    raise HiggsfieldError("Higgsfield zakończył zlecenie bez pliku wideo.", str(status)[:2000])
                return video["url"]
            if state in TERMINAL:
                reason = "Higgsfield odrzucił treść ujęcia (filtr bezpieczeństwa). Zmień opis sceny." \
                    if state == "nsfw" else f"Higgsfield nie wygenerował klipu: {status.get('error') or state}."
                raise HiggsfieldError(reason, str(status)[:2000])
            pause = delay + random.uniform(0, 0.5)
            self._sleep(pause)
            waited += pause
            delay = min(delay * 1.5, 10.0)
        raise HiggsfieldError("Higgsfield nie skończył klipu w 20 minut. Spróbuj ponownie.")

    def upload(self, content: bytes, content_type: str) -> str:
        """Plik wejściowy (np. pierwszy kadr) do magazynu Higgsfield; zwraca publiczny adres dla modelu."""
        slot = self._call("POST", "files/generate-upload-url", {"content_type": content_type})
        try:
            # Do adresu magazynu nie wysyłamy klucza Higgsfield: tylko nagłówki, które wskazało API.
            response = self._http.put(slot["upload_url"], content=content, headers=slot.get("upload_headers") or
                                      {"Content-Type": content_type}, timeout=httpx.Timeout(120.0))
        except httpx.HTTPError as error:
            raise HiggsfieldError("Nie udało się wysłać kadru do Higgsfield. Sprawdź internet.") from error
        if not response.is_success:
            raise HiggsfieldError(f"Higgsfield nie przyjął kadru (kod {response.status_code}).",
                                  f"PUT upload\nstatus: {response.status_code}\nodpowiedź: {response.text[:1000]}")
        return slot["public_url"]

    def download(self, url: str) -> bytes:
        """Gotowy klip spod adresu od Higgsfield. Przekierowania sprawdzamy sami: każdy adres musi być publicznym
        https (nie sieć lokalna), a plik nie może przekroczyć limitu."""
        for _ in range(MAX_REDIRECTS + 1):
            if not public_https(url):
                raise HiggsfieldError("Higgsfield podał nieprawidłowy adres klipu.", url[:300])
            try:
                with self._http.stream("GET", url, timeout=httpx.Timeout(300.0)) as response:
                    if response.is_redirect:
                        url = str(response.next_request.url) if response.next_request else ""
                        continue
                    if not response.is_success:
                        raise HiggsfieldError(f"Nie udało się pobrać klipu z Higgsfield (kod {response.status_code}).")
                    content = bytearray()
                    for chunk in response.iter_bytes():
                        content += chunk
                        if len(content) > MAX_CLIP_BYTES:
                            raise HiggsfieldError("Klip z Higgsfield jest większy niż dopuszczalne 500 MB.")
                    return bytes(content)
            except httpx.HTTPError as error:
                raise HiggsfieldError("Nie udało się pobrać klipu z Higgsfield.") from error
        raise HiggsfieldError("Higgsfield przekierował pobieranie klipu zbyt wiele razy.")
