"""Zależności wstrzykiwane do endpointów."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlmodel import Session

from studio.models import Brand, Credential
from studio.services.secrets import SecretBox
from studio.services.youtube import YouTubeClient


def get_session(request: Request):
    yield from request.app.state.get_session()


def get_secret_box(request: Request) -> SecretBox:
    return request.app.state.secret_box


SessionDep = Annotated[Session, Depends(get_session)]
SecretBoxDep = Annotated[SecretBox, Depends(get_secret_box)]


def get_brand(brand_id: str, session: SessionDep) -> Brand:
    brand = session.get(Brand, brand_id)
    if brand is None:
        raise HTTPException(404, "Nie znaleziono marki.")
    return brand


BrandDep = Annotated[Brand, Depends(get_brand)]


def get_youtube(request: Request, session: SessionDep, box: SecretBoxDep):
    credential = session.get(Credential, "youtube")
    if credential is None or credential.status != "connected":
        raise HTTPException(409, "Podłącz YouTube w Integracjach, żeby pobierać dane kanałów.")
    with request.app.state.http() as http:
        yield YouTubeClient(box.open(credential.secret), http)


YouTubeDep = Annotated[YouTubeClient, Depends(get_youtube)]
