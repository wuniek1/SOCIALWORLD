"""Klient Zernio (API v2): łączenie kont przez logowanie w serwisie, publikacja materiałów i ich wyniki.

Hasła podaje się tylko na stronie serwisu, a tokeny kont trzyma Zernio. Studio zna wyłącznie identyfikatory kont.
Jeden klucz może obsługiwać wielu użytkowników: konta każdej marki leżą w jej własnym profilu Zernio, a Studio pokazuje
i łączy tylko konta z profilu tej marki."""

import mimetypes
import uuid
from pathlib import Path

import httpx

from studio.security import public_https

API = "https://api.zernio.com/v2"
UPLOAD_TIMEOUT = httpx.Timeout(30.0, write=600.0, read=600.0)
PAGE = 100

EXPLAINED = {
    "duplicate_content": "Ten sam materiał trafił już na to konto w ciągu ostatniej doby.",
    "usage_limit_reached": "Plan Zernio nie pozwala na więcej. Sprawdź limity na zernio.com.",
    "account_not_found": "Zernio nie widzi już tego konta. Połącz je ponownie w Moich kontach.",
}


class ZernioError(Exception):
    """Błąd Zernio z komunikatem dla użytkownika; uncertain: nie wiadomo, czy zlecenie dotarło; missing: Zernio tego
    już nie ma."""

    def __init__(self, message: str, uncertain: bool = False, missing: bool = False):
        super().__init__(message)
        self.uncertain, self.missing = uncertain, missing


def _explain(response: httpx.Response) -> str:
    try:
        error = response.json().get("error") or {}
    except (ValueError, AttributeError):
        error = {}
    code, message = (error.get("code", ""), error.get("message", "")) if isinstance(error, dict) else ("", str(error))
    if code in EXPLAINED:
        return EXPLAINED[code]
    if response.status_code == 401:
        return "Zernio odrzuciło klucz. Sprawdź go w Integracjach."
    if response.status_code == 402:
        return "Zernio wymaga płatności: sprawdź rozliczenia na zernio.com."
    if response.status_code == 429:
        return "Zernio chwilowo ogranicza zapytania. Spróbuj za kilka minut."
    if response.status_code >= 500:
        return "Zernio jest chwilowo niedostępne. Spróbuj za chwilę."
    return f"Zernio odrzuciło zapytanie (kod {response.status_code}){': ' + message[:300] if message else '.'}"


class ZernioClient:
    def __init__(self, key: str, http: httpx.Client):
        self._headers = {"Authorization": f"Bearer {key}"}
        self._http = http

    def _call(self, method: str, path: str, body: dict | None = None, params: dict | None = None) -> dict:
        headers = {**self._headers, "Idempotency-Key": str(uuid.uuid4())} if method != "GET" else self._headers
        try:
            response = self._http.request(method, f"{API}/{path}", json=body, params=params, headers=headers,
                                          timeout=httpx.Timeout(60.0))
        except httpx.HTTPError as error:
            raise ZernioError("Brak połączenia z Zernio. Sprawdź internet.", uncertain=True) from error
        if not response.is_success:
            raise ZernioError(_explain(response), uncertain=response.status_code >= 500,
                              missing=response.status_code == 404)
        return response.json()

    # --- konta ---

    def profile(self, brand_id: str, name: str) -> str:
        """Profil marki w Zernio (grupa jej kont): istniejący albo nowy."""
        external_id = f"denega-{brand_id}"
        found = self._call("GET", "profiles", params={"externalId": external_id})["data"]
        if found:
            return found[0]["id"]
        return self._call("POST", "profiles", {"name": f"{name} ({external_id})"[:100], "externalId": external_id})["id"]

    def accounts(self, profile_id: str, platform: str) -> list[dict]:
        """Połączone konta jednego profilu."""
        return self._call("GET", "accounts", params={"profileId": profile_id, "platform": platform,
                                                     "status": "connected", "limit": PAGE})["data"]

    def account(self, account_id: str) -> dict:
        return self._call("GET", f"accounts/{account_id}")

    def disconnect(self, account_id: str) -> None:
        self._call("DELETE", f"accounts/{account_id}")

    def login(self, platform: str, profile_id: str, redirect_url: str) -> dict:
        """Rozpoczyna łączenie: authUrl to strona logowania serwisu."""
        connection = self._call("POST", "connections",
                                {"platform": platform, "profileId": profile_id, "redirectUrl": redirect_url})
        if not public_https(connection.get("authUrl") or ""):
            raise ZernioError("Zernio nie podało adresu logowania. Spróbuj ponownie.")
        return connection

    def connection(self, connection_id: str) -> dict:
        return self._call("GET", f"connections/{connection_id}")

    def choose(self, connection_id: str, option_id: str) -> dict:
        """Wybór strony albo organizacji, gdy logowanie obejmuje ich kilka."""
        return self._call("POST", f"connections/{connection_id}/complete", {"optionIds": [option_id]})

    def tiktok_privacy(self, account_id: str, photo: bool) -> list[dict]:
        """Widoczności, które TikTok pozwala teraz wybrać na tym koncie."""
        limits = self._call("GET", f"accounts/{account_id}/publishing-limits",
                            params={"mediaType": "photo" if photo else "video"})
        if not limits["canPostMore"]:
            raise ZernioError("TikTok nie przyjmie dziś więcej postów na to konto. Spróbuj jutro.")
        return [{"key": level["value"], "name": level["label"]} for level in limits["privacyLevels"]]

    # --- publikacja ---

    def upload(self, path: Path) -> str:
        """Wysyła plik do magazynu Zernio i zwraca adres do użycia w poście."""
        kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        target = self._call("POST", "media/uploads",
                            {"filename": path.name, "contentType": kind, "size": path.stat().st_size})
        if not public_https(target["uploadUrl"]):
            raise ZernioError("Zernio podało nieprawidłowy adres wysyłki pliku.")
        try:
            with path.open("rb") as content:  # bez klucza API: adres wysyłki ma własny podpis
                response = self._http.put(target["uploadUrl"], content=content, timeout=UPLOAD_TIMEOUT,
                                          headers={"Content-Type": kind})
        except httpx.HTTPError as error:
            raise ZernioError("Wysyłanie pliku do Zernio zostało przerwane. Spróbuj ponownie.") from error
        if not response.is_success:
            raise ZernioError(f"Magazyn plików Zernio odrzucił plik (kod {response.status_code}).")
        return self._call("POST", f"media/uploads/{target['id']}/complete")["url"]

    def create_post(self, body: dict) -> dict:
        return self._call("POST", "posts", body)

    def post(self, post_id: str) -> dict:
        return self._call("GET", f"posts/{post_id}")

    def find_post(self, external_id: str) -> dict | None:
        found = self._call("GET", "posts", params={"externalId": external_id})["data"]
        return found[0] if found else None

    def delete_post(self, post_id: str) -> None:
        self._call("DELETE", f"posts/{post_id}")

    def metrics(self, post_ids: list[str]) -> dict[str, dict]:
        """Wyniki postów według identyfikatora; bez liczb, których serwis nie podaje."""
        rows = self._call("GET", "metrics/posts", params={"postId": ",".join(post_ids), "limit": PAGE})["data"]
        return {row["postId"]: {key: value for key, value in row["metrics"].items() if value is not None}
                for row in rows if row.get("postId")}
