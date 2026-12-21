"""Eksport i import marki oraz przeniesienie projektu z innego narzędzia AI."""

import re
import zipfile

from fastapi import APIRouter, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from studio.api.deps import BrandDep, SessionDep
from studio.services import portable
from studio.services.portable import PortableError

router = APIRouter(prefix="/api", tags=["portable"])


class TransferIn(BaseModel):
    text: str = Field(min_length=2, max_length=200_000)


def _created(brand, notes: list[str]) -> dict:
    return {"brand_id": brand.id, "name": brand.name, "notes": notes}


@router.get("/brands/{brand_id}/export")
def export(brand: BrandDep, session: SessionDep, request: Request, media: bool = False) -> FileResponse:
    path = portable.export_zip(session, request.app.state.settings.data_dir, brand, media)
    slug = re.sub(r"[^a-z0-9]+", "-", brand.name.lower()).strip("-") or "marka"
    return FileResponse(path, media_type="application/zip", filename=f"{slug}-ai-brand-studio.zip",
                        background=BackgroundTask(path.unlink, missing_ok=True))


@router.post("/import", status_code=status.HTTP_201_CREATED)
def import_file(file: UploadFile, session: SessionDep, request: Request) -> dict:
    try:
        with zipfile.ZipFile(file.file) as archive:
            manifest, notes = portable.read_zip(archive)
            brand, more = portable.create_brand(session, request.app.state.settings.data_dir, manifest, archive)
    except zipfile.BadZipFile as error:
        raise HTTPException(422, "To nie jest plik ZIP. Wybierz plik wyeksportowany z aplikacji DËNËGA.") from error
    except PortableError as error:
        raise HTTPException(422, str(error)) from error
    return _created(brand, notes + more)


@router.get("/transfer/prompt")
def transfer_prompt() -> dict:
    return {"prompt": portable.transfer_prompt()}


@router.post("/transfer/preview")
def transfer_preview(data: TransferIn) -> dict:
    try:
        manifest, notes = portable.parse_text(data.text)
    except PortableError as error:
        raise HTTPException(422, str(error)) from error
    return {"summary": portable.summary(manifest), "notes": notes}


@router.post("/transfer", status_code=status.HTTP_201_CREATED)
def transfer(data: TransferIn, session: SessionDep, request: Request) -> dict:
    try:
        manifest, notes = portable.parse_text(data.text)
    except PortableError as error:
        raise HTTPException(422, str(error)) from error
    brand, more = portable.create_brand(session, request.app.state.settings.data_dir, manifest)
    return _created(brand, notes + more)
