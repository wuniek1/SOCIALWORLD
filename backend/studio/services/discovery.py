"""Jedna wyszukiwarka konkurencji dla wszystkich serwisów.

Dwa źródła, każde działa, jeśli jest podłączone:
- Claude z wyszukiwaniem w sieci (Łowca trendów) znajduje konta w każdym serwisie,
- YouTube Data API dokłada kanały z twardymi liczbami i ocenia ich viralowość:
  ile razy najlepszy film przebił liczbę subskrypcji.
Błąd jednego źródła nie przerywa drugiego, tylko trafia do uwag.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from sqlmodel import Session, delete, select

from studio.models import Brand, Channel, CompetitorCandidate, DiscoveryProfile, DismissedChannel, now
from studio.services import usage, web_discovery
from studio.services.ai import AIError
from studio.services.llm import Brain
from studio.services.prompts import system_prompt
from studio.services.youtube import VideoInfo, YouTubeClient, YouTubeError

MAX_PHRASES = 5
SEARCH_COST = 100
SHORT_MAX_SECONDS = 180
REGION_BY_MARKET = {
    "polska": "PL", "poland": "PL", "usa": "US", "stany zjednoczone": "US", "wielka brytania": "GB",
    "uk": "GB", "niemcy": "DE", "germany": "DE", "czechy": "CZ", "ukraina": "UA", "hiszpania": "ES",
    "francja": "FR", "włochy": "IT",
}
LANGUAGE_BY_BRAND = {"pl": "pl", "en": "en", "pl_en": ""}
DURATION_FILTER = {"any": "any", "short": "short", "long": "any"}


@dataclass
class SearchResult:
    candidates: list[CompetitorCandidate] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def profile_for(session: Session, brand: Brand) -> DiscoveryProfile:
    """Zapisany kierunek albo domyślny, wyprowadzony z Brand DNA."""
    profile = session.get(DiscoveryProfile, brand.id)
    if profile:
        return profile
    return DiscoveryProfile(
        brand_id=brand.id,
        phrases=[brand.niche[:80]],
        region=REGION_BY_MARKET.get(brand.market.strip().lower(), ""),
        language=LANGUAGE_BY_BRAND.get(brand.language, ""),
    )


def youtube_cost(phrase_count: int) -> int:
    """Górna granica w jednostkach YouTube: wyszukiwania plus paczki po 50 filmów i 50 kanałów."""
    return phrase_count * (SEARCH_COST + 2)


def dismissed_key(platform: str, external_id: str) -> str:
    return f"{platform}:{external_id}"


def run(session: Session, brand: Brand, profile: DiscoveryProfile,
        youtube: YouTubeClient | None, brain: Brain | None) -> SearchResult:
    result = SearchResult()
    from_web: list[CompetitorCandidate] = []
    from_youtube: list[CompetitorCandidate] = []

    if brain:
        try:
            completion = brain.complete(system_prompt(session, brand, "trend_analyst"),
                                         web_discovery.prompt_for(profile), max_searches=5, country=profile.region)
            usage.record(session, brand.id, "trend_analyst", "discovery", completion)
            from_web = [_from_web(brand.id, account) for account in web_discovery.parse_accounts(completion.text)]
        except AIError as error:
            result.notes.append(f"Wyszukiwanie w sieci: {error}")
    else:
        result.notes.append("Podłącz Claude w Integracjach, żeby przeszukiwać Instagram, TikTok, Facebook i LinkedIn.")

    if youtube:
        try:
            from_youtube = _youtube_candidates(brand.id, profile, youtube)
        except YouTubeError as error:
            result.notes.append(f"YouTube: {error}")
    else:
        result.notes.append("Podłącz YouTube w Integracjach, żeby dostać liczby i ocenę viralowości kanałów.")

    known = _known(session, brand.id)
    session.exec(delete(CompetitorCandidate).where(CompetitorCandidate.brand_id == brand.id))
    for candidate in _merge(from_web, from_youtube):
        if not _is_known(candidate, known):
            session.add(candidate)
            result.candidates.append(candidate)

    profile.last_run_at = now()
    session.add(profile)
    session.flush()
    return result


def _from_web(brand_id: str, account: web_discovery.WebAccount) -> CompetitorCandidate:
    return CompetitorCandidate(
        brand_id=brand_id, platform=account.platform, external_id=account.external_id, title=account.title,
        handle=account.handle, url=account.url, followers=account.followers, reason=account.reason,
        best_content_url=account.best_content_url, content_types=account.content_types,
        source="web", rank=account.rank,
    )


def _youtube_candidates(brand_id: str, profile: DiscoveryProfile, client: YouTubeClient) -> list[CompetitorCandidate]:
    published_after = now() - timedelta(days=profile.period_days)
    video_ids: set[str] = set()
    for phrase in profile.phrases:
        video_ids |= set(client.search_videos(phrase, published_after, profile.region, profile.language,
                                              DURATION_FILTER[profile.video_format]))

    by_channel: dict[str, list[VideoInfo]] = defaultdict(list)
    for channel_id, video in client.videos(sorted(video_ids)):
        if _matches_format(video, profile.video_format):
            by_channel[channel_id].append(video)

    candidates = []
    for info in client.channels(list(by_channel)):
        if not _in_size_range(info.subscribers, profile):
            continue
        videos = by_channel[info.external_id]
        best = max(videos, key=lambda video: video.views)
        shorts = any(video.duration_s <= SHORT_MAX_SECONDS for video in videos)
        candidates.append(CompetitorCandidate(
            brand_id=brand_id, platform="youtube", external_id=info.external_id, title=info.title,
            handle=info.handle, url=f"https://www.youtube.com/channel/{info.external_id}",
            thumbnail_url=info.thumbnail_url, followers=info.subscribers,
            reach_ratio=round(best.views / info.subscribers, 1) if info.subscribers else None,
            best_content_title=best.title, best_content_url=f"https://www.youtube.com/watch?v={best.external_id}",
            best_content_views=best.views, content_types=["shorts"] if shorts else ["wideo"],
            source="youtube", rank=len(candidates),
        ))
    return candidates


def _matches_format(video: VideoInfo, video_format: str) -> bool:
    if video_format == "short":
        return video.duration_s <= SHORT_MAX_SECONDS
    if video_format == "long":
        return video.duration_s > SHORT_MAX_SECONDS
    return True


def _in_size_range(followers: int | None, profile: DiscoveryProfile) -> bool:
    if followers is None:
        return profile.min_subscribers == 0 and profile.max_subscribers == 0
    if followers < profile.min_subscribers:
        return False
    return profile.max_subscribers == 0 or followers <= profile.max_subscribers


def _merge(from_web: list[CompetitorCandidate], from_youtube: list[CompetitorCandidate]) -> list[CompetitorCandidate]:
    """Kanał YouTube znaleziony w obu źródłach łączymy: liczby z API, uzasadnienie i pozycja z sieci."""
    web_by_handle = {c.handle.lower(): c for c in from_web if c.platform == "youtube" and c.handle}
    merged_web = set()
    for candidate in from_youtube:
        web = web_by_handle.get(candidate.handle.lower())
        if web:
            candidate.reason, candidate.rank, candidate.source = web.reason, web.rank, "web+youtube"
            merged_web.add(id(web))
    combined = [c for c in from_web if id(c) not in merged_web] + from_youtube
    unique = {(c.platform, c.external_id): c for c in reversed(combined)}
    return ranked(list(unique.values()))


def ranked(candidates: list[CompetitorCandidate]) -> list[CompetitorCandidate]:
    """Najpierw konta polecone przez Łowcę (w jego kolejności), potem kanały z samego YouTube według viralowości."""
    return sorted(candidates, key=lambda c: (c.source == "youtube", c.rank if c.source != "youtube" else 0,
                                             -(c.reach_ratio or 0)))


def _known(session: Session, brand_id: str) -> set[str]:
    channels = session.exec(select(Channel).where(Channel.brand_id == brand_id)).all()
    keys = {dismissed_key(c.platform, c.external_id) for c in channels}
    keys |= {dismissed_key(c.platform, c.handle.lstrip("@").lower()) for c in channels if c.handle}
    keys |= set(session.exec(select(DismissedChannel.external_id).where(DismissedChannel.brand_id == brand_id)).all())
    return keys


def _is_known(candidate: CompetitorCandidate, known: set[str]) -> bool:
    keys = {dismissed_key(candidate.platform, candidate.external_id)}
    if candidate.handle:
        keys.add(dismissed_key(candidate.platform, candidate.handle.lstrip("@").lower()))
    return bool(keys & known)


def results(session: Session, brand_id: str) -> list[CompetitorCandidate]:
    known = _known(session, brand_id)
    rows = session.exec(select(CompetitorCandidate).where(CompetitorCandidate.brand_id == brand_id)).all()
    return ranked([row for row in rows if not _is_known(row, known)])


def dismiss(session: Session, brand_id: str, platform: str, external_id: str) -> None:
    key = dismissed_key(platform, external_id)
    exists = session.exec(select(DismissedChannel).where(
        DismissedChannel.brand_id == brand_id, DismissedChannel.external_id == key)).first()
    if not exists:
        session.add(DismissedChannel(brand_id=brand_id, external_id=key))


def clear_results(session: Session, brand_id: str) -> None:
    """Usuwa listę znalezionych kont. Pominięte konta zostają pominięte."""
    session.exec(delete(CompetitorCandidate).where(CompetitorCandidate.brand_id == brand_id))
