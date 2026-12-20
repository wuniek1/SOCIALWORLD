"""Kanały marki: dodawanie, odświeżanie danych i wskaźniki filmów."""

from datetime import datetime, timezone
from statistics import median

from sqlmodel import Session, delete, select

from studio.models import Brand, ChangeLog, Channel, ChannelSnapshot, Video, VideoSnapshot, now
from studio.services.social import ProfileError, parse_profile
from studio.services.youtube import ChannelInfo, VideoInfo, YouTubeClient, YouTubeError, parse_channel

ROLES = {"own": "Twój kanał", "competitor": "Konkurencja"}
SHORT_MAX_SECONDS = 180


def channels_of(session: Session, brand_id: str, platform: str | None = None) -> list[Channel]:
    query = select(Channel).where(Channel.brand_id == brand_id)
    if platform:
        query = query.where(Channel.platform == platform)
    return list(session.exec(query.order_by(Channel.role.desc(), Channel.created_at)).all())


def add_profile(session: Session, brand: Brand, platform: str, text: str, role: str) -> Channel:
    """Profil zapisany bez pobierania danych: inne serwisy albo YouTube bez podłączonego klucza."""
    profile = parse_profile(platform, text)
    duplicate = session.exec(select(Channel).where(
        Channel.brand_id == brand.id, Channel.platform == platform, Channel.external_id == profile.external_id)).first()
    if duplicate:
        raise ProfileError(f"Profil {profile.handle} jest już na liście.")
    channel = Channel(brand_id=brand.id, platform=platform, role=role, external_id=profile.external_id,
                      handle=profile.handle, title=profile.handle)
    session.add(channel)
    session.add(ChangeLog(brand_id=brand.id, area="channels", summary=f"Dodano profil {platform}: {profile.handle}"))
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
    video = session.exec(
        select(Video).where(Video.channel_id == channel_id, Video.external_id == info.external_id)
    ).first() or Video(channel_id=channel_id, external_id=info.external_id, title=info.title,
                       published_at=info.published_at)
    for field in ("title", "published_at", "duration_s", "thumbnail_url", "views", "likes", "comments"):
        setattr(video, field, getattr(info, field))
    video.updated_at = now()
    session.add(video)
    session.flush()
    session.add(VideoSnapshot(video_id=video.id, views=info.views, likes=info.likes, comments=info.comments))


def remove_channel(session: Session, channel: Channel) -> None:
    """Usuwa kanał razem z filmami i całą historią pomiarów, od najgłębszych danych."""
    video_ids = select(Video.id).where(Video.channel_id == channel.id)
    session.exec(delete(VideoSnapshot).where(VideoSnapshot.video_id.in_(video_ids)))
    session.exec(delete(Video).where(Video.channel_id == channel.id))
    session.exec(delete(ChannelSnapshot).where(ChannelSnapshot.channel_id == channel.id))
    session.add(ChangeLog(brand_id=channel.brand_id, area="channels", summary=f"Usunięto kanał: {channel.title}"))
    session.delete(channel)


def video_rows(session: Session, channel: Channel, today: datetime | None = None) -> list[dict]:
    """Filmy z wynikiem względem mediany kanału, osobno dla Shorts i dłuższych filmów."""
    today = today or datetime.now(timezone.utc)
    videos = session.exec(
        select(Video).where(Video.channel_id == channel.id).order_by(Video.published_at.desc())
    ).all()
    medians = {}
    for is_short in (True, False):
        views = [video.views for video in videos if (video.duration_s <= SHORT_MAX_SECONDS) == is_short]
        medians[is_short] = median(views) if views else 0

    rows = []
    for video in videos:
        is_short = video.duration_s <= SHORT_MAX_SECONDS
        published = video.published_at if video.published_at.tzinfo else video.published_at.replace(tzinfo=timezone.utc)
        age_days = max((today - published).total_seconds() / 86400, 1 / 24)
        reactions = (video.likes or 0) + (video.comments or 0)
        rows.append({
            "id": video.external_id,
            "title": video.title,
            "url": f"https://www.youtube.com/watch?v={video.external_id}",
            "thumbnail_url": video.thumbnail_url,
            "published_at": published,
            "is_short": is_short,
            "duration_s": video.duration_s,
            "views": video.views,
            "likes": video.likes,
            "comments": video.comments,
            "views_per_day": round(video.views / age_days),
            "engagement": round(reactions / video.views * 100, 2) if video.views else None,
            "vs_median": round(video.views / medians[is_short], 2) if medians[is_short] else None,
        })
    return rows
