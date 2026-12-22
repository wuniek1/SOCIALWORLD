"""Łączenie własnych kont do publikacji: logowanie na stronie serwisu przez Zernio."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel, Field

from studio.api.deps import BrandDep, SecretBoxDep, SessionDep
from studio.catalog.process import OTHER_PLATFORM
from studio.models import Channel
from studio.services import delivery
from studio.services.publishing import PublishingError
from studio.services.zernio import ZernioClient, ZernioError

router = APIRouter(prefix="/api/brands/{brand_id}/channels/{channel_id}/connection", tags=["connect"])
REMOTE_ID = r"^[A-Za-z0-9_-]{1,80}$"  # trafia do adresu zapytania, więc bez ukośników i kropek


class AccountIn(BaseModel):
    account_id: str = Field(pattern=REMOTE_ID)


class OptionIn(BaseModel):
    option_id: str = Field(min_length=1, max_length=200)


def own_channel(brand: BrandDep, channel_id: int, session: SessionDep) -> Channel:
    channel = session.get(Channel, channel_id)
    if channel is None or channel.brand_id != brand.id or channel.role != "own" or channel.platform == OTHER_PLATFORM:
        raise HTTPException(404, "Nie ma takiego własnego konta.")
    return channel


def zernio(session: SessionDep, request: Request, box: SecretBoxDep) -> Iterator[ZernioClient]:
    try:
        with request.app.state.http() as http:
            yield delivery.client_for(session, box, http)
    except PublishingError as error:
        raise HTTPException(409, str(error)) from error
    except ZernioError as error:
        raise HTTPException(502, str(error)) from error


ChannelDep = Annotated[Channel, Depends(own_channel)]
ConnectionId = Annotated[str, Path(pattern=REMOTE_ID)]
ZernioDep = Annotated[ZernioClient, Depends(zernio)]


@router.get("")
def available(brand: BrandDep, channel: ChannelDep, session: SessionDep, client: ZernioDep) -> list[dict]:
    """Konta tego serwisu, które są już w Zernio i można je od razu wskazać."""
    return delivery.free_accounts(session, client, brand, channel.platform)


@router.put("")
def use(data: AccountIn, brand: BrandDep, channel: ChannelDep, session: SessionDep, client: ZernioDep) -> Channel:
    free = delivery.free_accounts(session, client, brand, channel.platform)
    if data.account_id not in {account["id"] for account in free}:
        raise HTTPException(409, "Tego konta nie można wybrać. Odśwież listę.")
    delivery.link(session, channel, client.account(data.account_id))
    session.refresh(channel)
    return channel


@router.delete("")
def disconnect(channel: ChannelDep, session: SessionDep, client: ZernioDep) -> Channel:
    delivery.disconnect(session, client, channel)
    session.refresh(channel)
    return channel


@router.post("/login")
def login(brand: BrandDep, channel: ChannelDep, request: Request, client: ZernioDep) -> dict:
    return delivery.login(client, brand, channel, request.app.state.settings.public_url)


@router.get("/login/{connection_id}")
def login_state(connection_id: ConnectionId, brand: BrandDep, channel: ChannelDep, session: SessionDep,
                client: ZernioDep) -> dict:
    return delivery.login_state(session, client, channel, delivery.own_login(client, brand, channel, connection_id))


@router.post("/login/{connection_id}")
def choose(connection_id: ConnectionId, data: OptionIn, brand: BrandDep, channel: ChannelDep, session: SessionDep,
           client: ZernioDep) -> dict:
    delivery.own_login(client, brand, channel, connection_id)
    return delivery.login_state(session, client, channel, client.choose(connection_id, data.option_id))
