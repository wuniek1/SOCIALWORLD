"""Kanały i profile marki oraz konkurencji, pogrupowane według serwisów."""

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from studio.api.deps import BrandDep, SecretBoxDep, SessionDep, YouTubeDep, connected_secret, youtube_client
from studio.catalog.process import PLATFORM_DATA
from studio.models import Channel
from studio.services import channels as service
from studio.services.social import ProfileError, detect_platform
from studio.services.youtube import YouTubeError

router = APIRouter(prefix="/api/brands/{brand_id}/channels", tags=["channels"])
NOTES = {item.key: item.note for item in PLATFORM_DATA}


class ChannelIn(BaseModel):
    address: str = Field(min_length=2, max_length=300)
    role: str = Field(pattern="^(own|competitor)$")
    platform: str | None = Field(default=None, pattern="^(youtube|instagram|tiktok|facebook|linkedin)$")


def _channel(session: SessionDep, brand_id: str, channel_id: int) -> Channel:
    channel = session.get(Channel, channel_id)
    if channel is None or channel.brand_id != brand_id:
        raise HTTPException(404, "Nie znaleziono kanału.")
    return channel


@router.get("")
def list_channels(brand: BrandDep, session: SessionDep, platform: str | None = None,
                  role: str | None = None) -> list[Channel]:
    return [c for c in service.channels_of(session, brand.id, platform) if role is None or c.role == role]


@router.post("", status_code=status.HTTP_201_CREATED)
def add_channel(data: ChannelIn, brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep) -> Channel:
    platform = data.platform or detect_platform(data.address)
    if platform is None:
        raise HTTPException(422, "Nie rozpoznaję serwisu. Wklej pełny link do profilu albo wybierz serwis.")
    try:
        if platform == "youtube" and connected_secret(session, box, "youtube"):
            with youtube_client(request, session, box) as youtube:
                channel = service.add_channel(session, brand, data.address, data.role, youtube)
        else:
            channel = service.add_profile(session, brand, platform, data.address, data.role)
    except (YouTubeError, ProfileError) as error:
        raise HTTPException(422, str(error)) from error
    session.commit()
    session.refresh(channel)
    return channel


@router.post("/sync")
def sync_all(brand: BrandDep, session: SessionDep, youtube: YouTubeDep) -> list[Channel]:
    for channel in service.channels_of(session, brand.id, "youtube"):
        service.sync_channel(session, channel, youtube)
    session.commit()
    return service.channels_of(session, brand.id)


@router.post("/{channel_id}/sync")
def sync_one(channel_id: int, brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep) -> Channel:
    channel = _channel(session, brand.id, channel_id)
    if channel.platform != "youtube":
        raise HTTPException(409, NOTES[channel.platform])
    with youtube_client(request, session, box) as youtube:
        service.sync_channel(session, channel, youtube)
    session.commit()
    session.refresh(channel)
    return channel


@router.get("/{channel_id}/videos")
def videos(channel_id: int, brand: BrandDep, session: SessionDep) -> list[dict]:
    return service.video_rows(session, _channel(session, brand.id, channel_id))


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(channel_id: int, brand: BrandDep, session: SessionDep) -> None:
    service.remove_channel(session, _channel(session, brand.id, channel_id))
    session.commit()
