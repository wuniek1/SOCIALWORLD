"""Dane profili z Instagrama, TikToka i Facebooka przez gotowe narzędzia (aktory) Apify.

Każdy serwis ma jeden aktor uruchamiany raz dla wszystkich obserwowanych profili naraz.
Wynik sprowadzamy do wspólnego formatu: dane profilu i lista ostatnich materiałów.
"""

from dataclasses import dataclass, field
from datetime import datetime

import httpx

API = "https://api.apify.com/v2/actors/{actor}/run-sync-get-dataset-items"
RUN_TIMEOUT_SECONDS = 240
POSTS_PER_PROFILE = 20

ACTORS = {
    "instagram": "apify~instagram-profile-scraper",
    "tiktok": "clockworks~tiktok-profile-scraper",
    "facebook": "apify~facebook-posts-scraper",
}
SUPPORTED = frozenset(ACTORS)


class ApifyError(Exception):
    """Błąd z komunikatem, który można pokazać użytkownikowi."""


@dataclass(frozen=True)
class PostInfo:
    external_id: str
    url: str
    title: str
    published_at: datetime
    kind: str
    views: int | None
    likes: int | None
    comments: int | None
    shares: int | None = None
    thumbnail_url: str = ""


@dataclass
class ProfileData:
    title: str = ""
    followers: int | None = None
    post_count: int = 0
    thumbnail_url: str = ""
    posts: list[PostInfo] = field(default_factory=list)
    error: str = ""


def _time(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _int(value) -> int | None:
    return int(value) if isinstance(value, (int, float)) else None


def _explain(status: int) -> str:
    if status == 401:
        return "Apify odrzucił token. Sprawdź go w Integracjach."
    if status in (402, 403):
        return "Apify odmówił uruchomienia: sprawdź limit planu lub środki na koncie Apify."
    if status == 408:
        return "Pobieranie danych trwało zbyt długo. Spróbuj z mniejszą liczbą profili."
    if status == 429:
        return "Apify chwilowo ogranicza zapytania. Spróbuj za kilka minut."
    return f"Apify odpowiedział błędem (kod {status})."


class ApifyClient:
    def __init__(self, token: str, http: httpx.Client):
        self._token = token
        self._http = http
        self.results: dict[str, int] = {}

    def _run(self, platform: str, payload: dict) -> list[dict]:
        url = API.format(actor=ACTORS[platform])
        try:
            response = self._http.post(url, json=payload, params={"timeout": RUN_TIMEOUT_SECONDS},
                                       headers={"Authorization": f"Bearer {self._token}"},
                                       timeout=httpx.Timeout(RUN_TIMEOUT_SECONDS + 30))
        except httpx.HTTPError as error:
            raise ApifyError("Brak połączenia z Apify. Sprawdź internet.") from error
        if not response.is_success:
            raise ApifyError(_explain(response.status_code))
        items = response.json()
        items = items if isinstance(items, list) else []
        self.results[platform] = self.results.get(platform, 0) + len(items)
        return items

    def profiles(self, platform: str, names: dict[str, str]) -> dict[str, ProfileData]:
        """Dane wielu profili jednego serwisu. Klucz: identyfikator profilu w aplikacji."""
        if platform == "instagram":
            return self._instagram(names)
        if platform == "tiktok":
            return self._tiktok(names)
        return self._facebook(names)

    def _instagram(self, names: dict[str, str]) -> dict[str, ProfileData]:
        items = self._run("instagram", {"usernames": list(names.values())})
        by_name = {str(item.get("username", "")).lower(): item for item in items}
        result = {}
        for key, name in names.items():
            item = by_name.get(name.lower())
            if item is None:
                result[key] = ProfileData(error="Nie znaleziono profilu albo jest prywatny.")
                continue
            posts = []
            for post in item.get("latestPosts", []):
                published = _time(post.get("timestamp"))
                if published is None or not post.get("url"):
                    continue
                kind = {"Video": "reel", "Sidecar": "carousel"}.get(post.get("type"), "image")
                posts.append(PostInfo(
                    external_id=str(post.get("shortCode") or post.get("id")), url=post["url"],
                    title=(post.get("caption") or "").strip()[:200], published_at=published, kind=kind,
                    views=None, likes=_int(post.get("likesCount")), comments=_int(post.get("commentsCount")),
                    thumbnail_url=post.get("displayUrl", ""),
                ))
            result[key] = ProfileData(
                title=item.get("fullName") or item.get("username", ""), followers=_int(item.get("followersCount")),
                post_count=_int(item.get("postsCount")) or 0, thumbnail_url=item.get("profilePicUrl", ""),
                posts=posts,
            )
        return result

    def _tiktok(self, names: dict[str, str]) -> dict[str, ProfileData]:
        items = self._run("tiktok", {
            "profiles": list(names.values()), "resultsPerPage": POSTS_PER_PROFILE,
            "shouldDownloadCovers": False, "shouldDownloadSlideshowImages": False,
            "shouldDownloadSubtitles": False, "shouldDownloadVideos": False,
        })
        result = {key: ProfileData(error="Nie znaleziono profilu albo jest prywatny.") for key in names}
        key_by_name = {name.lower(): key for key, name in names.items()}
        for item in items:
            author = item.get("authorMeta") or {}
            key = key_by_name.get(str(author.get("name", "")).lower())
            published = _time(item.get("createTimeISO"))
            if key is None or "errorCode" in item or published is None or not item.get("webVideoUrl"):
                continue
            profile = result[key]
            if profile.error:
                result[key] = profile = ProfileData(
                    title=author.get("nickName") or author.get("name", ""), followers=_int(author.get("fans")),
                    post_count=_int(author.get("video")) or 0, thumbnail_url=author.get("avatar", ""))
            profile.posts.append(PostInfo(
                external_id=str(item.get("id")), url=item["webVideoUrl"], title=(item.get("text") or "").strip()[:200],
                published_at=published, kind="short", views=_int(item.get("playCount")),
                likes=_int(item.get("diggCount")), comments=_int(item.get("commentCount")),
                shares=_int(item.get("shareCount")),
            ))
        return result

    def _facebook(self, names: dict[str, str]) -> dict[str, ProfileData]:
        urls = {key: f"https://www.facebook.com/{name}/" for key, name in names.items()}
        items = self._run("facebook", {"startUrls": [{"url": url} for url in urls.values()],
                                       "resultsLimit": POSTS_PER_PROFILE, "onlyPostsNewerThan": "60 days"})
        result = {key: ProfileData(error="Nie znaleziono strony albo nie ma publicznych postów.") for key in names}
        key_by_name = {name.lower(): key for key, name in names.items()}
        for item in items:
            source = str(item.get("inputUrl") or item.get("facebookUrl") or "").rstrip("/").rsplit("/", 1)[-1].lower()
            key = key_by_name.get(source)
            published = _time(item.get("time"))
            if key is None or published is None or not item.get("url"):
                continue
            profile = result[key]
            if profile.error:
                result[key] = profile = ProfileData(title=item.get("pageName", ""),
                                                    thumbnail_url=(item.get("user") or {}).get("profilePic") or "")
            profile.posts.append(PostInfo(
                external_id=str(item.get("postId") or item["url"]), url=item["url"],
                title=(item.get("text") or "").strip()[:200], published_at=published,
                kind="video" if item.get("viewsCount") else "post", views=_int(item.get("viewsCount")),
                likes=_int(item.get("likes")), comments=_int(item.get("comments")), shares=_int(item.get("shares")),
            ))
        for profile in result.values():
            profile.post_count = len(profile.posts)
        return result
