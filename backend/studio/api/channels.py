"""Kanały YouTube marki i konkurencji: dodawanie, odświeżanie, lista filmów."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from studio.api.deps import BrandDep, SessionDep, YouTubeDep
from studio.models import Channel
from studio.services import channels as service
from studio.services.youtube import YouTubeError

router = APIRouter(prefix="/api/brands/{brand_id}/channels", tags=["channels"])


class ChannelIn(BaseModel):
    address: str = Field(min_length=2, max_length=300)
    role: str = Field(pattern="^(own|competitor)$")


def _channel(session: SessionDep, brand_id: str, channel_id: int) -> Channel:
    channel = session.get(Channel, channel_id)
    if channel is None or channel.brand_id != brand_id:
        raise HTTPException(404, "Nie znaleziono kanału.")
    return channel


@router.get("")
def list_channels(brand: BrandDep, session: SessionDep) -> list[Channel]:
    return service.channels_of(session, brand.id)


@router.post("", status_code=status.HTTP_201_CREATED)
def add_channel(data: ChannelIn, brand: BrandDep, session: SessionDep, youtube: YouTubeDep) -> Channel:
    try:
        channel = service.add_channel(session, brand, data.address, data.role, youtube)
    except YouTubeError as error:
        raise HTTPException(422, str(error)) from error
    session.commit()
    session.refresh(channel)
    return channel


@router.post("/sync")
def sync_all(brand: BrandDep, session: SessionDep, youtube: YouTubeDep) -> list[Channel]:
    channels = service.channels_of(session, brand.id)
    for channel in channels:
        service.sync_channel(session, channel, youtube)
    session.commit()
    return service.channels_of(session, brand.id)


@router.post("/{channel_id}/sync")
def sync_one(channel_id: int, brand: BrandDep, session: SessionDep, youtube: YouTubeDep) -> Channel:
    channel = service.sync_channel(session, _channel(session, brand.id, channel_id), youtube)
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
