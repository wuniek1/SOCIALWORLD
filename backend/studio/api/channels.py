"""Kanały i profile marki oraz konkurencji, pogrupowane według serwisów."""

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator

from studio.api.deps import BrandDep, SecretBoxDep, SessionDep, connected_secret, youtube_client
from studio.catalog.process import OTHER_PLATFORM, PLATFORM_DATA
from studio.models import Channel, RefreshSettings
from studio.services import channels as service
from studio.services import refresh_jobs, usage
from studio.services.social import ProfileError, detect_platform
from studio.services.youtube import YouTubeError

router = APIRouter(prefix="/api/brands/{brand_id}/channels", tags=["channels"])
MANUAL = {item.key: item.note for item in PLATFORM_DATA if not item.automatic}


class ChannelIn(BaseModel):
    address: str = Field(min_length=2, max_length=300)
    role: str = Field(pattern="^(own|competitor)$")
    platform: str | None = Field(default=None, pattern="^(youtube|instagram|tiktok|facebook|linkedin|other)$")
    name: str = Field(default="", max_length=60)


class ChannelIds(BaseModel):
    ids: list[int] = Field(min_length=1)


def _channel(session: SessionDep, brand_id: str, channel_id: int) -> Channel:
    channel = session.get(Channel, channel_id)
    if channel is None or channel.brand_id != brand_id:
        raise HTTPException(404, "Nie znaleziono kanału.")
    return channel


@router.get("")
def list_channels(brand: BrandDep, session: SessionDep, platform: str | None = None,
                  role: str | None = None) -> list[Channel]:
    return [c for c in service.channels_of(session, brand.id, platform) if role is None or c.role == role]


@router.get("/trends")
def trends(brand: BrandDep, session: SessionDep) -> dict[int, dict]:
    return service.trends(session, brand.id)


@router.post("", status_code=status.HTTP_201_CREATED)
def add_channel(data: ChannelIn, brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep) -> Channel:
    platform = data.platform or detect_platform(data.address)
    if platform is None:
        raise HTTPException(422, "Nie rozpoznaję serwisu. Wklej pełny link do profilu albo wybierz serwis.")
    name = data.name.strip()
    if platform == OTHER_PLATFORM and (data.role != "own" or len(name) < 2):
        raise HTTPException(422, "Nazwij konto, np. „Blog” albo „Threads”." if data.role == "own"
                            else "Do obserwowania dodasz konta z serwisów z listy.")
    try:
        if platform == "youtube" and connected_secret(session, box, "youtube"):
            with youtube_client(request, session, box) as youtube:
                channel = service.add_channel(session, brand, data.address, data.role, youtube)
                usage.record_clients(session, brand.id, "channel_add", youtube=youtube)
        else:
            channel = service.add_profile(session, brand, platform, data.address, data.role, name)
    except (YouTubeError, ProfileError) as error:
        raise HTTPException(422, str(error)) from error
    session.commit()
    session.refresh(channel)
    return channel


def _sync(session: SessionDep, request: Request, box: SecretBoxDep, brand_id: str, channels: list[Channel]) -> list[str]:
    with request.app.state.http() as http:
        return service.sync_with_sources(session, box, http, request.app.state.settings.data_dir, brand_id, channels)


@router.post("/sync")
def sync_all(brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep,
             role: str | None = None, chosen: ChannelIds | None = None) -> dict:
    """Odświeża wszystkie konta z danej grupy albo tylko wskazane."""
    channels = [c for c in service.channels_of(session, brand.id)
                if (role is None or c.role == role) and (chosen is None or c.id in chosen.ids)]
    notes = _sync(session, request, box, brand.id, channels)
    session.commit()
    return {"channels": [c for c in service.channels_of(session, brand.id) if role is None or c.role == role],
            "notes": notes}


@router.post("/{channel_id}/sync")
def sync_one(channel_id: int, brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep) -> Channel:
    channel = _channel(session, brand.id, channel_id)
    if channel.platform in MANUAL:
        raise HTTPException(409, MANUAL[channel.platform])
    notes = _sync(session, request, box, brand.id, [channel])
    if notes:
        raise HTTPException(409, notes[0])
    session.commit()
    session.refresh(channel)
    return channel


@router.get("/{channel_id}/videos")
def videos(channel_id: int, brand: BrandDep, session: SessionDep) -> list[dict]:
    return service.video_rows(session, _channel(session, brand.id, channel_id))


def _remove(session: SessionDep, channels: list[Channel]) -> None:
    if any(channel.zernio_id for channel in channels):
        raise HTTPException(409, "To konto jest połączone do publikacji. Najpierw je odłącz.")
    for channel in channels:
        service.remove_channel(session, channel)


@router.delete("/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(channel_id: int, brand: BrandDep, session: SessionDep) -> None:
    _remove(session, [_channel(session, brand.id, channel_id)])
    session.commit()


@router.post("/remove", status_code=status.HTTP_204_NO_CONTENT)
def remove_many(chosen: ChannelIds, brand: BrandDep, session: SessionDep) -> None:
    _remove(session, [_channel(session, brand.id, channel_id) for channel_id in set(chosen.ids)])
    session.commit()


class RefreshIn(BaseModel):
    days: list[int] = Field(default_factory=list, max_length=refresh_jobs.MAX_DAYS)
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")

    @field_validator("days")
    @classmethod
    def _days(cls, value: list[int]) -> list[int]:
        if any(day not in range(7) for day in value) or len(set(value)) != len(value):
            raise ValueError("Wybierz różne dni tygodnia.")
        return sorted(value)


@router.get("/refresh-settings")
def refresh_settings(brand: BrandDep, session: SessionDep) -> RefreshSettings:
    return refresh_jobs.settings_for(session, brand.id)


@router.put("/refresh-settings")
def save_refresh_settings(data: RefreshIn, brand: BrandDep, session: SessionDep) -> RefreshSettings:
    settings = refresh_jobs.settings_for(session, brand.id)
    settings.days, settings.time = data.days, data.time
    session.add(settings)
    session.commit()
    session.refresh(settings)
    return settings
