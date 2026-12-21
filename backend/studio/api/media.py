"""Materiały marki: wgrywanie, lista, podgląd, opis i usuwanie plików."""

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from studio.api.deps import BrandDep, SessionDep
from studio.models import MediaAsset
from studio.services import media
from studio.services.media import MediaError

router = APIRouter(prefix="/api/brands/{brand_id}/media", tags=["media"])
NO_SNIFF = {"X-Content-Type-Options": "nosniff"}


class MediaUpdate(BaseModel):
    description: str = Field(default="", max_length=1000)
    tags: list[str] = Field(default_factory=list, max_length=30)


def _data(request: Request) -> Path:
    return request.app.state.settings.data_dir


def _out(asset: MediaAsset) -> dict:
    return asset.model_dump(exclude={"stored", "brand_id"})


def _asset(session: SessionDep, brand_id: str, asset_id: int) -> MediaAsset:
    asset = session.get(MediaAsset, asset_id)
    if not asset or asset.brand_id != brand_id:
        raise HTTPException(404, "Nie ma takiego materiału.")
    return asset


@router.get("")
def list_media(brand: BrandDep, session: SessionDep, request: Request,
               kind: str = Query(default="", pattern="^(image|video|audio|document)?$"),
               q: str = Query(default="", max_length=100)) -> dict:
    everything = media.assets_of(session, brand.id)
    return {
        "assets": [_out(a) for a in media.assets_of(session, brand.id, kind, q)],
        "kinds": [{"key": key, "name": name, "count": sum(a.kind == key for a in everything)}
                  for key, name in media.KINDS.items()],
        "total_size": sum(a.size for a in everything),
        "free_space": media.free_space(_data(request)),
        "accept": sorted(s for group in media.EXTENSIONS.values() for s in group),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def upload(file: UploadFile, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    try:
        return _out(media.add(session, _data(request), brand.id, file.filename or "", file.file))
    except MediaError as error:
        raise HTTPException(422, str(error)) from error


@router.patch("/{asset_id}")
def update(asset_id: int, data: MediaUpdate, brand: BrandDep, session: SessionDep) -> dict:
    asset = _asset(session, brand.id, asset_id)
    asset.description = data.description.strip()
    asset.tags = media.clean_tags(data.tags)
    session.add(asset)
    session.commit()
    session.refresh(asset)
    return _out(asset)


@router.get("/{asset_id}/file")
def file(asset_id: int, brand: BrandDep, session: SessionDep, request: Request,
         download: bool = False) -> FileResponse:
    asset = _asset(session, brand.id, asset_id)
    path = media.path_of(_data(request), asset)
    if not path.is_file():
        raise HTTPException(404, "Pliku nie ma już na dysku.")
    inline = asset.kind != "document" and not download
    return FileResponse(path, media_type=media.MEDIA_TYPES[path.suffix], filename=asset.filename,
                        content_disposition_type="inline" if inline else "attachment", headers=NO_SNIFF)


@router.get("/{asset_id}/thumb")
def thumb(asset_id: int, brand: BrandDep, session: SessionDep, request: Request) -> FileResponse:
    path = media.thumb_of(_data(request), _asset(session, brand.id, asset_id))
    if not path.is_file():
        raise HTTPException(404, "Ten materiał nie ma miniatury.")
    return FileResponse(path, media_type="image/jpeg", headers=NO_SNIFF)


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(asset_id: int, brand: BrandDep, session: SessionDep, request: Request) -> None:
    media.remove(session, _data(request), _asset(session, brand.id, asset_id))
