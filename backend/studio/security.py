"""Zabezpieczenia warstwy HTTP: pochodzenie żądań, nagłówki przeglądarki i adresy plików od dostawców.

Studio odpowiada tylko na tym komputerze (TrustedHost), ale otwarta w przeglądarce obca strona mogłaby wysłać
do niego żądanie „w tle” (CSRF). Dlatego żądania zmieniające dane muszą przyjść ze Studio albo spoza przeglądarki.
W wersji SaaS ten strażnik zostaje, a dochodzi sesja z ciasteczkiem SameSite i token CSRF."""

import ipaddress
from urllib.parse import urlsplit

from starlette.types import ASGIApp, Receive, Scope, Send

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; "
       "media-src 'self' blob:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; "
       "form-action 'self'; frame-ancestors 'none'")
HEADERS = [
    (b"content-security-policy", CSP.encode()),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), payment=()"),
    (b"cross-origin-opener-policy", b"same-origin"),
]


def _header(scope: Scope, name: bytes) -> str:
    return next((value.decode("latin-1") for key, value in scope["headers"] if key == name), "")


def foreign_request(scope: Scope, allowed_hosts: tuple[str, ...]) -> bool:
    """Żądanie zmieniające dane, wysłane przez przeglądarkę z innej strony niż Studio."""
    if scope["method"] in SAFE_METHODS:
        return False
    if _header(scope, b"sec-fetch-site") == "cross-site":
        return True
    origin = _header(scope, b"origin")
    if not origin:
        return False  # narzędzia spoza przeglądarki i stare przeglądarki bez nagłówka Origin
    host = urlsplit(origin).hostname or ""
    return origin == "null" or host not in allowed_hosts


class Guard:
    """Odrzuca obce żądania (403) i dodaje nagłówki bezpieczeństwa do każdej odpowiedzi."""

    def __init__(self, app: ASGIApp, allowed_hosts: tuple[str, ...]):
        self.app = app
        self.allowed_hosts = allowed_hosts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if foreign_request(scope, self.allowed_hosts):
            body = '{"detail":"Żądanie z obcej strony zostało zablokowane."}'.encode()
            await send({"type": "http.response.start", "status": 403,
                        "headers": [(b"content-type", b"application/json"), *HEADERS]})
            await send({"type": "http.response.body", "body": body})
            return

        async def with_headers(message):
            if message["type"] == "http.response.start":
                present = {key.lower() for key, _ in message.get("headers", [])}
                message["headers"] = [*message.get("headers", []), *(h for h in HEADERS if h[0] not in present)]
            await send(message)

        await self.app(scope, receive, with_headers)


def public_https(url: str) -> bool:
    """Adres pliku od dostawcy (klip, obraz): tylko https i nie do sieci lokalnej (ochrona przed SSRF)."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host or host == "localhost" or host.endswith((".local", ".internal")):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return True
    return address.is_global
