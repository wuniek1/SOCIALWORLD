"""Zdjęcia profilowe kont: obserwowanych i własnych, znalezionych w wyszukiwaniu oraz partnerów."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from studio.api.deps import BrandDep, SessionDep
from studio.services import avatars

router = APIRouter(prefix="/api/brands/{brand_id}/avatars", tags=["avatars"])
CACHE = {"Cache-Control": "private, max-age=604800"}


@router.get("/{kind}/{account_id}")
def avatar(kind: Literal["channel", "candidate", "partner"], account_id: int, brand: BrandDep, session: SessionDep,
           request: Request) -> FileResponse:
    account = session.get(avatars.ACCOUNTS[kind], account_id)
    path = None
    if account is not None and account.brand_id == brand.id and account.thumbnail_url:
        with request.app.state.http() as http:
            path = avatars.picture(http, request.app.state.settings.data_dir, brand.id, account.thumbnail_url)
    if path is None:
        raise HTTPException(404, "To konto nie ma zdjęcia.")
    return FileResponse(path, media_type="image/jpeg", headers=CACHE)
