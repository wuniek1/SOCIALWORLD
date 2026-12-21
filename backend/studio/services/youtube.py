"""Klient YouTube Data API v3: tylko odczyt publicznych danych kanałów i filmów.

Koszt jednego odświeżenia kanału to 3 jednostki z dziennego limitu 10 000.
"""

import re
from dataclasses import dataclass
from datetime import datetime

import httpx

API = "https://www.googleapis.com/youtube/v3"
CHANNEL_ID = re.compile(r"(UC[\w-]{22})")
HANDLE_URL = re.compile(r"youtube\.com/@([\w.\-]+)", re.IGNORECASE)
USER_URL = re.compile(r"youtube\.com/user/([\w.\-]+)", re.IGNORECASE)
LEGACY_URL = re.compile(r"youtube\.com/c/", re.IGNORECASE)
PLAIN_NAME = re.compile(r"^@?([\w.\-]{3,100})$")
DURATION = re.compile(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


class YouTubeError(Exception):
    """Błąd z komunikatem, który można pokazać użytkownikowi."""


@dataclass(frozen=True)
class ChannelRef:
    kind: str
    value: str


@dataclass(frozen=True)
class ChannelInfo:
    external_id: str
    handle: str
    title: str
    thumbnail_url: str
    uploads_playlist: str
    subscribers: int | None
    views: int
    video_count: int


@dataclass(frozen=True)
class VideoInfo:
    external_id: str
    title: str
    published_at: datetime
    duration_s: int
    thumbnail_url: str
    views: int
    likes: int | None
    comments: int | None


def parse_channel(text: str) -> ChannelRef:
    """Rozpoznaje link do kanału, @nazwę albo identyfikator UC…"""
    text = text.strip()
    if match := CHANNEL_ID.search(text):
        return ChannelRef("id", match.group(1))
    if match := HANDLE_URL.search(text):
        return ChannelRef("handle", match.group(1))
    if match := USER_URL.search(text):
        return ChannelRef("username", match.group(1))
    if LEGACY_URL.search(text):
        raise YouTubeError("Ten adres nie wskazuje kanału jednoznacznie. Otwórz kanał i skopiuj adres z @nazwą.")
    if match := PLAIN_NAME.match(text):
        return ChannelRef("handle", match.group(1))
    raise YouTubeError("Nie rozpoznaję kanału. Wklej link do kanału, @nazwę albo identyfikator UC…")


def parse_duration(value: str) -> int:
    match = DURATION.fullmatch(value or "")
    if not match:
        return 0
    days, hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def _number(value: str | None) -> int | None:
    return int(value) if value is not None else None


def _thumbnail(snippet: dict) -> str:
    thumbnails = snippet.get("thumbnails", {})
    for size in ("medium", "high", "default"):
        if size in thumbnails:
            return thumbnails[size]["url"]
    return ""


def _explain(response: httpx.Response) -> str:
    reasons = {error.get("reason") for error in response.json().get("error", {}).get("errors", [])} \
        if response.headers.get("content-type", "").startswith("application/json") else set()
    if "quotaExceeded" in reasons or "dailyLimitExceeded" in reasons:
        return "Dzisiejszy limit zapytań YouTube jest wyczerpany. Spróbuj jutro."
    if response.status_code in (400, 401, 403):
        return "YouTube odrzucił klucz. Sprawdź go w Integracjach."
    return f"YouTube odpowiedział błędem (kod {response.status_code}). Spróbuj później."


QUOTA_COST = {"search": 100}


class YouTubeClient:
    def __init__(self, api_key: str, http: httpx.Client):
        self._key = api_key
        self._http = http
        self.units = 0

    def _get(self, resource: str, **params) -> list[dict]:
        self.units += QUOTA_COST.get(resource, 1)
        try:
            response = self._http.get(f"{API}/{resource}", params={**params, "key": self._key})
        except httpx.HTTPError as error:
            raise YouTubeError("Brak połączenia z YouTube. Sprawdź internet.") from error
        if not response.is_success:
            raise YouTubeError(_explain(response))
        return response.json().get("items", [])

    def channel(self, ref: ChannelRef) -> ChannelInfo:
        lookup = {"id": "id", "handle": "forHandle", "username": "forUsername"}[ref.kind]
        items = self._get("channels", part="snippet,statistics,contentDetails", **{lookup: ref.value})
        if not items:
            raise YouTubeError("Nie znaleziono takiego kanału na YouTube.")
        return self._channel(items[0])

    @staticmethod
    def _channel(item: dict) -> ChannelInfo:
        snippet, stats = item["snippet"], item.get("statistics", {})
        return ChannelInfo(
            external_id=item["id"],
            handle=snippet.get("customUrl", ""),
            title=snippet["title"],
            thumbnail_url=_thumbnail(snippet),
            uploads_playlist=item["contentDetails"]["relatedPlaylists"]["uploads"],
            subscribers=None if stats.get("hiddenSubscriberCount") else _number(stats.get("subscriberCount")),
            views=int(stats.get("viewCount", 0)),
            video_count=int(stats.get("videoCount", 0)),
        )

    def search_videos(self, phrase: str, published_after: datetime, region: str, language: str,
                      duration: str, limit: int = 50) -> list[str]:
        """Identyfikatory najczęściej oglądanych filmów dla frazy. Koszt: 100 jednostek."""
        params = {
            "part": "id", "type": "video", "q": phrase, "order": "viewCount", "maxResults": limit,
            "publishedAfter": published_after.strftime("%Y-%m-%dT%H:%M:%SZ"), "videoDuration": duration,
        }
        if region:
            params["regionCode"] = region
        if language:
            params["relevanceLanguage"] = language
        return [item["id"]["videoId"] for item in self._get("search", **params) if "videoId" in item.get("id", {})]

    def videos(self, ids: list[str]) -> list[tuple[str, VideoInfo]]:
        """Filmy z identyfikatorem kanału, w paczkach po 50. Koszt: 1 jednostka na paczkę."""
        result = []
        for start in range(0, len(ids), 50):
            items = self._get("videos", part="snippet,statistics,contentDetails", id=",".join(ids[start:start + 50]))
            result += [(item["snippet"]["channelId"], self._video(item)) for item in items]
        return result

    def channels(self, ids: list[str]) -> list[ChannelInfo]:
        """Dane wielu kanałów, w paczkach po 50. Koszt: 1 jednostka na paczkę."""
        result = []
        for start in range(0, len(ids), 50):
            items = self._get("channels", part="snippet,statistics,contentDetails", id=",".join(ids[start:start + 50]))
            result += [self._channel(item) for item in items]
        return result

    def recent_videos(self, uploads_playlist: str, limit: int = 50) -> list[VideoInfo]:
        entries = self._get("playlistItems", part="contentDetails", playlistId=uploads_playlist, maxResults=limit)
        ids = [entry["contentDetails"]["videoId"] for entry in entries]
        if not ids:
            return []
        return [video for _, video in self.videos(ids)]

    @staticmethod
    def _video(item: dict) -> VideoInfo:
        snippet, stats = item["snippet"], item.get("statistics", {})
        return VideoInfo(
            external_id=item["id"],
            title=snippet["title"],
            published_at=datetime.fromisoformat(snippet["publishedAt"].replace("Z", "+00:00")),
            duration_s=parse_duration(item.get("contentDetails", {}).get("duration", "")),
            thumbnail_url=_thumbnail(snippet),
            views=int(stats.get("viewCount", 0)),
            likes=_number(stats.get("likeCount")),
            comments=_number(stats.get("commentCount")),
        )
