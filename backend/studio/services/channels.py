"""Kanały marki: dodawanie, odświeżanie danych i wskaźniki filmów."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median

from sqlmodel import Session, delete, func, select

from studio.catalog.process import PLATFORM_NAMES
from studio.models import Brand, ChangeLog, Channel, ChannelSnapshot, Video, VideoSnapshot, now
from studio.services import apify, avatars, costs, usage
from studio.services.apify import ApifyClient, ApifyError, PostInfo, ProfileData
from studio.services.credentials import connected_secret
from studio.services.social import ProfileError, parse_profile
from studio.services.youtube import ChannelInfo, VideoInfo, YouTubeClient, YouTubeError, parse_channel

SHORT_MAX_SECONDS = 180
SHORT_KINDS = {"short", "reel"}


def channels_of(session: Session, brand_id: str, platform: str | None = None) -> list[Channel]:
    query = select(Channel).where(Channel.brand_id == brand_id)
    if platform:
        query = query.where(Channel.platform == platform)
    return list(session.exec(query.order_by(Channel.role.desc(), Channel.created_at)).all())


def add_profile(session: Session, brand: Brand, platform: str, text: str, role: str, name: str = "") -> Channel:
    """Profil zapisany bez pobierania danych: inne serwisy albo YouTube bez podłączonego klucza. Własna nazwa
    opisuje konto spoza listy serwisów."""
    profile = parse_profile(platform, text)
    duplicate = session.exec(select(Channel).where(
        Channel.brand_id == brand.id, Channel.platform == platform, Channel.external_id == profile.external_id)).first()
    if duplicate:
        raise ProfileError(f"Profil {profile.handle} jest już na liście.")
    channel = Channel(brand_id=brand.id, platform=platform, role=role, external_id=profile.external_id,
                      handle=profile.handle, title=name or profile.handle)
    session.add(channel)
    session.add(ChangeLog(brand_id=brand.id, area="channels", summary=f"Dodano profil {PLATFORM_NAMES[platform]}: {channel.title}"))
    session.flush()
    return channel


def add_channel(session: Session, brand: Brand, text: str, role: str, client: YouTubeClient) -> Channel:
    info = client.channel(parse_channel(text))
    duplicate = session.exec(select(Channel).where(
        Channel.brand_id == brand.id, Channel.platform == "youtube", Channel.external_id == info.external_id)).first()
    if duplicate:
        raise YouTubeError(f"Kanał „{info.title}” jest już na liście.")
    channel = Channel(brand_id=brand.id, role=role, external_id=info.external_id)
    session.add(channel)
    session.add(ChangeLog(brand_id=brand.id, area="channels", summary=f"Dodano kanał: {info.title}"))
    sync_channel(session, channel, client, info)
    return channel


def sync_channel(session: Session, channel: Channel, client: YouTubeClient, info: ChannelInfo | None = None) -> Channel:
    """Pobiera aktualne dane. Błąd zapisuje przy kanale, a poprzednie dane zostają."""
    try:
        info = info or client.channel(parse_channel(channel.external_id))
        videos = client.recent_videos(info.uploads_playlist)
    except YouTubeError as error:
        channel.error = str(error)
        session.add(channel)
        session.flush()
        return channel

    if channel.external_id != info.external_id:
        duplicate = session.exec(select(Channel).where(
            Channel.brand_id == channel.brand_id, Channel.platform == "youtube",
            Channel.external_id == info.external_id)).first()
        if duplicate:
            channel.error = f"Kanał „{info.title}” jest już na liście. Usuń ten wpis."
            session.add(channel)
            session.flush()
            return channel
        channel.external_id = info.external_id
    for field in ("handle", "title", "thumbnail_url", "uploads_playlist", "subscribers", "views", "video_count"):
        setattr(channel, field, getattr(info, field))
    channel.synced_at = now()
    channel.error = ""
    session.add(channel)
    session.flush()
    session.add(ChannelSnapshot(channel_id=channel.id, subscribers=info.subscribers,
                                views=info.views, video_count=info.video_count))
    for video_info in videos:
        _store_video(session, channel.id, video_info)
    return channel


def _store_video(session: Session, channel_id: int, info: VideoInfo) -> None:
    kind = "short" if info.duration_s <= SHORT_MAX_SECONDS else "video"
    _store(session, channel_id, info.external_id, title=info.title, published_at=info.published_at,
           url=f"https://www.youtube.com/watch?v={info.external_id}", kind=kind, duration_s=info.duration_s,
           thumbnail_url=info.thumbnail_url, views=info.views, views_known=True, likes=info.likes,
           comments=info.comments, shares=None)


def _store_post(session: Session, channel_id: int, info: PostInfo) -> None:
    _store(session, channel_id, info.external_id, title=info.title, published_at=info.published_at, url=info.url,
           kind=info.kind, duration_s=0, thumbnail_url=info.thumbnail_url, views=info.views or 0,
           views_known=info.views is not None, likes=info.likes, comments=info.comments, shares=info.shares)


def _store(session: Session, channel_id: int, external_id: str, **values) -> None:
    video = session.exec(
        select(Video).where(Video.channel_id == channel_id, Video.external_id == external_id)
    ).first() or Video(channel_id=channel_id, external_id=external_id, title=values["title"],
                       published_at=values["published_at"])
    for name, value in values.items():
        setattr(video, name, value)
    video.updated_at = now()
    session.add(video)
    session.flush()
    session.add(VideoSnapshot(video_id=video.id, views=values["views"], likes=values["likes"],
                              comments=values["comments"]))


def sync_profiles(session: Session, channels: list[Channel], client: ApifyClient) -> None:
    """Instagram, TikTok, Facebook: jedno uruchomienie aktora na serwis dla wszystkich profili."""
    by_platform: dict[str, list[Channel]] = {}
    for channel in channels:
        by_platform.setdefault(channel.platform, []).append(channel)
    for platform, group in by_platform.items():
        try:
            data = client.profiles(platform, {str(c.id): c.external_id for c in group})
        except ApifyError as error:
            for channel in group:
                channel.error = str(error)
                session.add(channel)
            continue
        for channel in group:
            _apply_profile(session, channel, data[str(channel.id)])
    session.flush()


def _apply_profile(session: Session, channel: Channel, profile: ProfileData) -> None:
    if profile.error:
        channel.error = profile.error
        session.add(channel)
        return
    channel.title = profile.title or channel.title
    channel.subscribers = profile.followers
    channel.video_count = profile.post_count
    channel.thumbnail_url = profile.thumbnail_url
    channel.synced_at = now()
    channel.error = ""
    session.add(channel)
    session.flush()
    session.add(ChannelSnapshot(channel_id=channel.id, subscribers=profile.followers, video_count=profile.post_count))
    for post in profile.posts:
        _store_post(session, channel.id, post)


def remove_channel(session: Session, channel: Channel) -> None:
    """Usuwa kanał razem z filmami i całą historią pomiarów, od najgłębszych danych."""
    video_ids = select(Video.id).where(Video.channel_id == channel.id)
    session.exec(delete(VideoSnapshot).where(VideoSnapshot.video_id.in_(video_ids)))
    session.exec(delete(Video).where(Video.channel_id == channel.id))
    session.exec(delete(ChannelSnapshot).where(ChannelSnapshot.channel_id == channel.id))
    session.add(ChangeLog(brand_id=channel.brand_id, area="channels", summary=f"Usunięto kanał: {channel.title}"))
    session.delete(channel)


def trends(session: Session, brand_id: str, today: datetime | None = None) -> dict[int, dict]:
    """Do listy kont: przebieg liczby obserwujących (90 dni), zmiana w procentach (30 dni) i liczba materiałów (30 dni)."""
    today = today or datetime.now(UTC)
    month_ago = today - timedelta(days=30)
    of_brand = select(Channel.id).where(Channel.brand_id == brand_id)
    result = {channel_id: {"history": [], "growth": None, "recent": 0} for channel_id in session.exec(of_brand)}

    month_start: dict[int, int] = {}
    for channel_id, taken_at, subscribers in session.exec(
        select(ChannelSnapshot.channel_id, ChannelSnapshot.taken_at, ChannelSnapshot.subscribers)
        .where(ChannelSnapshot.channel_id.in_(of_brand), ChannelSnapshot.taken_at >= today - timedelta(days=90),
               ChannelSnapshot.subscribers.is_not(None))
        .order_by(ChannelSnapshot.taken_at)
    ):
        result[channel_id]["history"].append(subscribers)
        if (taken_at if taken_at.tzinfo else taken_at.replace(tzinfo=UTC)) >= month_ago:
            month_start.setdefault(channel_id, subscribers)
    for channel_id, start in month_start.items():
        history = result[channel_id]["history"]
        if start and len(history) > 1:
            result[channel_id]["growth"] = round((history[-1] / start - 1) * 100, 1)

    for channel_id, count in session.exec(
        select(Video.channel_id, func.count()).where(Video.channel_id.in_(of_brand), Video.published_at >= month_ago)
        .group_by(Video.channel_id)
    ):
        result[channel_id]["recent"] = count
    return result


def _reach(video: Video) -> int:
    """Miara zasięgu: wyświetlenia, a gdy serwis ich nie podaje, polubienia z komentarzami."""
    return video.views if video.views_known else (video.likes or 0) + (video.comments or 0)


def video_rows(session: Session, channel: Channel, today: datetime | None = None) -> list[dict]:
    """Materiały z wynikiem względem mediany konta, osobno dla krótkich form i pozostałych."""
    today = today or datetime.now(UTC)
    videos = session.exec(
        select(Video).where(Video.channel_id == channel.id).order_by(Video.published_at.desc())
    ).all()
    medians = {}
    for is_short in (True, False):
        values = [_reach(video) for video in videos if (video.kind in SHORT_KINDS) == is_short]
        medians[is_short] = median(values) if values else 0

    rows = []
    for video in videos:
        is_short = video.kind in SHORT_KINDS
        published = video.published_at if video.published_at.tzinfo else video.published_at.replace(tzinfo=UTC)
        age_days = max((today - published).total_seconds() / 86400, 1 / 24)
        reactions = (video.likes or 0) + (video.comments or 0)
        views = video.views if video.views_known else None
        rows.append({
            "id": video.external_id,
            "title": video.title or "(bez opisu)",
            "url": video.url or f"https://www.youtube.com/watch?v={video.external_id}",
            "thumbnail_url": video.thumbnail_url,
            "published_at": published,
            "kind": video.kind,
            "is_short": is_short,
            "duration_s": video.duration_s,
            "views": views,
            "likes": video.likes,
            "comments": video.comments,
            "shares": video.shares,
            "views_per_day": round(views / age_days) if views is not None else None,
            "engagement": round(reactions / views * 100, 2) if views else None,
            "vs_median": round(_reach(video) / medians[is_short], 2) if medians[is_short] else None,
        })
    return rows


def sync_with_sources(session: Session, box, http, data_dir: Path, brand_id: str, channels: list[Channel]) -> list[str]:
    """Odświeża kanały źródłami, które są podłączone. Zwraca uwagi o tych, których nie dało się odświeżyć."""
    youtube_key = connected_secret(session, box, "youtube")
    apify_key = connected_secret(session, box, "apify")
    notes = set()
    youtube = YouTubeClient(youtube_key, http) if youtube_key else None
    for channel in [c for c in channels if c.platform == "youtube"]:
        if youtube:
            sync_channel(session, channel, youtube)
        else:
            notes.add("Podłącz YouTube w Integracjach, żeby pobierać dane kanałów YouTube.")
    profiles = [c for c in channels if c.platform in apify.SUPPORTED]
    scraper = ApifyClient(apify_key, http) if profiles and apify_key else None
    if scraper:
        costs.ensure_budget(session, brand_id)
        sync_profiles(session, profiles, scraper)
    elif profiles:
        notes.add("Podłącz Apify w Integracjach, żeby pobierać dane z Instagrama, TikToka i Facebooka.")
    usage.record_clients(session, brand_id, "sync", youtube=youtube, apify=scraper)
    avatars.refresh(session, http, data_dir, brand_id, channels)
    return sorted(notes)
