"""Rozpoznawanie profili w każdym serwisie z linku albo @nazwy, bez łączenia z internetem."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from studio.catalog.process import OTHER_PLATFORM, PLATFORM_NAMES
from studio.services.youtube import YouTubeError, parse_channel


class ProfileError(Exception):
    """Błąd z komunikatem, który można pokazać użytkownikowi."""


@dataclass(frozen=True)
class Profile:
    external_id: str
    handle: str
    url: str


@dataclass(frozen=True)
class Pattern:
    link: re.Pattern
    name: re.Pattern
    url: str


PATTERNS = {
    "instagram": Pattern(re.compile(r"instagram\.com/([A-Za-z0-9._]{1,30})", re.I),
                         re.compile(r"^@?([A-Za-z0-9._]{1,30})$"), "https://www.instagram.com/{}/"),
    "tiktok": Pattern(re.compile(r"tiktok\.com/@([A-Za-z0-9._]{2,24})", re.I),
                      re.compile(r"^@?([A-Za-z0-9._]{2,24})$"), "https://www.tiktok.com/@{}"),
    "facebook": Pattern(re.compile(r"facebook\.com/(?!profile\.php)([A-Za-z0-9.\-]{5,50})", re.I),
                        re.compile(r"^@?([A-Za-z0-9.\-]{5,50})$"), "https://www.facebook.com/{}"),
    "linkedin": Pattern(re.compile(r"linkedin\.com/(?:company|in)/([A-Za-z0-9\-_%]{2,100})", re.I),
                        re.compile(r"^([A-Za-z0-9\-_]{2,100})$"), "https://www.linkedin.com/company/{}/"),
}
RESERVED = {"p", "reel", "reels", "explore", "stories", "watch", "groups", "share", "video"}


def _youtube(text: str) -> Profile:
    try:
        ref = parse_channel(text)
    except YouTubeError as error:
        raise ProfileError(str(error)) from error
    if ref.kind == "id":
        return Profile(ref.value, "", f"https://www.youtube.com/channel/{ref.value}")
    return Profile(ref.value.lower(), f"@{ref.value}", f"https://www.youtube.com/@{ref.value}")


def _other(text: str) -> Profile:
    """Konto spoza listy serwisów: sam link, który da się otworzyć w przeglądarce."""
    known = detect_platform(text)
    if known:
        raise ProfileError(f"To link do serwisu {PLATFORM_NAMES[known]}. Wybierz go z listy, a Studio pobierze wyniki.")
    text = text.strip()
    try:
        parts = urlsplit(text if "://" in text else f"https://{text}")
    except ValueError:
        parts = urlsplit("")
    if parts.scheme not in {"http", "https"} or "." not in (parts.hostname or "") or re.search(r"\s", text):
        raise ProfileError("Wklej link do konta, np. https://www.threads.net/@twoja.marka.")
    address = f"{parts.netloc.lower()}{parts.path.rstrip('/')}{'?' + parts.query if parts.query else ''}"
    return Profile(f"{parts.scheme}://{address}", address.removeprefix("www."), f"{parts.scheme}://{address}")


def parse_profile(platform: str, text: str) -> Profile:
    if platform == OTHER_PLATFORM:
        return _other(text)
    if platform == "youtube":
        return _youtube(text)
    pattern = PATTERNS[platform]
    text = text.strip().rstrip("/")
    match = pattern.link.search(text) or pattern.name.match(text)
    if not match or match.group(1).lower() in RESERVED:
        raise ProfileError("Nie rozpoznaję profilu. Wklej link do profilu albo jego @nazwę.")
    name = match.group(1)
    url = text if platform == "linkedin" and "linkedin.com/in/" in text.lower() else pattern.url.format(name)
    return Profile(external_id=name.lower(), handle=f"@{name}" if platform != "linkedin" else name, url=url)


HOSTS = {
    "youtube.com": "youtube", "youtu.be": "youtube", "instagram.com": "instagram", "tiktok.com": "tiktok",
    "facebook.com": "facebook", "fb.com": "facebook", "linkedin.com": "linkedin",
}
HOST = re.compile(r"(?:https?://)?(?:[a-z0-9-]+\.)*([a-z0-9-]+\.[a-z]+)(?:/|$)", re.IGNORECASE)


def detect_platform(address: str) -> str | None:
    """Serwis rozpoznany z linku albo None, gdy to sama @nazwa."""
    match = HOST.match(address.strip())
    return HOSTS.get(match.group(1).lower()) if match else None
