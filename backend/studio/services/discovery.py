"""Wyszukiwanie konkurencji: kanały, których filmy w niszy marki rosną najszybciej.

Kanał oceniamy po najlepszym znalezionym filmie: ile razy więcej ma wyświetleń
niż kanał ma subskrypcji. Mały kanał z dużym filmem to sygnał viralowości.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import timedelta

from sqlmodel import Session, delete, select

from studio.models import Brand, Channel, DiscoveryCandidate, DiscoveryProfile, DismissedChannel, now
from studio.services.youtube import VideoInfo, YouTubeClient

SEARCH_COST = 100
MAX_PHRASES = 5
SHORT_MAX_SECONDS = 180
REGION_BY_MARKET = {
    "polska": "PL", "poland": "PL", "usa": "US", "stany zjednoczone": "US", "wielka brytania": "GB",
    "uk": "GB", "niemcy": "DE", "germany": "DE", "czechy": "CZ", "ukraina": "UA", "hiszpania": "ES",
    "francja": "FR", "włochy": "IT",
}
LANGUAGE_BY_BRAND = {"pl": "pl", "en": "en", "pl_en": ""}
DURATION_FILTER = {"any": "any", "short": "short", "long": "any"}


@dataclass(frozen=True)
class Found:
    channel_id: str
    video: VideoInfo
    phrases: frozenset[str]


def profile_for(session: Session, brand: Brand) -> DiscoveryProfile:
    """Zapisany kierunek albo domyślny, wyprowadzony z Brand DNA."""
    profile = session.get(DiscoveryProfile, brand.id)
    if profile:
        return profile
    return DiscoveryProfile(
        brand_id=brand.id,
        region=REGION_BY_MARKET.get(brand.market.strip().lower(), ""),
        language=LANGUAGE_BY_BRAND.get(brand.language, ""),
    )


def estimated_cost(phrase_count: int) -> int:
    """Górna granica w jednostkach YouTube: wyszukiwania plus paczki po 50 filmów i 50 kanałów."""
    return phrase_count * (SEARCH_COST + 2)


def _matches_format(video: VideoInfo, video_format: str) -> bool:
    if video_format == "short":
        return video.duration_s <= SHORT_MAX_SECONDS
    if video_format == "long":
        return video.duration_s > SHORT_MAX_SECONDS
    return True


def _in_size_range(subscribers: int | None, profile: DiscoveryProfile) -> bool:
    if subscribers is None:
        return profile.min_subscribers == 0 and profile.max_subscribers == 0
    if subscribers < profile.min_subscribers:
        return False
    return profile.max_subscribers == 0 or subscribers <= profile.max_subscribers


def run(session: Session, brand: Brand, profile: DiscoveryProfile, client: YouTubeClient) -> list[DiscoveryCandidate]:
    published_after = now() - timedelta(days=profile.period_days)
    phrases_of: dict[str, set[str]] = defaultdict(set)
    for phrase in profile.phrases:
        for video_id in client.search_videos(phrase, published_after, profile.region, profile.language,
                                             DURATION_FILTER[profile.video_format]):
            phrases_of[video_id].add(phrase)

    found = [Found(channel_id, video, frozenset(phrases_of[video.external_id]))
             for channel_id, video in client.videos(list(phrases_of))
             if _matches_format(video, profile.video_format)]

    skip = _known_channels(session, brand.id)
    by_channel: dict[str, list[Found]] = defaultdict(list)
    for item in found:
        if item.channel_id not in skip:
            by_channel[item.channel_id].append(item)

    session.exec(delete(DiscoveryCandidate).where(DiscoveryCandidate.brand_id == brand.id))
    candidates = []
    for info in client.channels(list(by_channel)):
        if not _in_size_range(info.subscribers, profile):
            continue
        items = by_channel[info.external_id]
        best = max(items, key=lambda item: item.video.views).video
        candidate = DiscoveryCandidate(
            brand_id=brand.id,
            external_id=info.external_id,
            title=info.title,
            handle=info.handle,
            thumbnail_url=info.thumbnail_url,
            subscribers=info.subscribers,
            matched_videos=len(items),
            matched_views=sum(item.video.views for item in items),
            best_video_id=best.external_id,
            best_video_title=best.title,
            best_video_views=best.views,
            reach_ratio=round(best.views / info.subscribers, 1) if info.subscribers else None,
            phrases=sorted(set().union(*(item.phrases for item in items))),
        )
        session.add(candidate)
        candidates.append(candidate)

    profile.last_run_at = now()
    session.add(profile)
    return ranked(candidates)


def _known_channels(session: Session, brand_id: str) -> set[str]:
    added = session.exec(select(Channel.external_id).where(Channel.brand_id == brand_id)).all()
    dismissed = session.exec(select(DismissedChannel.external_id).where(DismissedChannel.brand_id == brand_id)).all()
    return set(added) | set(dismissed)


def ranked(candidates: list[DiscoveryCandidate]) -> list[DiscoveryCandidate]:
    return sorted(candidates, key=lambda c: (c.reach_ratio or 0, c.best_video_views), reverse=True)


def results(session: Session, brand_id: str) -> list[DiscoveryCandidate]:
    known = _known_channels(session, brand_id)
    rows = session.exec(select(DiscoveryCandidate).where(DiscoveryCandidate.brand_id == brand_id)).all()
    return ranked([row for row in rows if row.external_id not in known])


def dismiss(session: Session, brand_id: str, external_id: str) -> None:
    exists = session.exec(select(DismissedChannel).where(
        DismissedChannel.brand_id == brand_id, DismissedChannel.external_id == external_id)).first()
    if not exists:
        session.add(DismissedChannel(brand_id=brand_id, external_id=external_id))
