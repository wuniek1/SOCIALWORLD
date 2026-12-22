"""Kreator logo marki (Branding) i szkicu marki (First Wave): te same akcje na dwóch adresach."""

import io
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from studio.api.deps import BrandDep, SecretBoxDep, SessionDep, get_brand
from studio.api.first_wave import get_draft
from studio.catalog.layouts import DEFAULT_LAYOUT
from studio.catalog.logo import STYLE_PROMPTS, STYLES
from studio.models import Brand, BrandDraft
from studio.services import branding, graphics, logo, logo_art
from studio.services.colors import INK, WHITE
from studio.services.jobs import JobError
from studio.services.logo_art import LogoArtError

PREVIEW_WIDTH = 720
SAMPLE_HEADLINE = "Tak wygląda Twój post"
DEFAULT_COLORS = {"primary": INK, "secondary": WHITE, "accent": "#FFB300"}


class NoteIn(BaseModel):
    mark: str = Field(min_length=1, max_length=40)
    note: str = Field(max_length=400)

    @field_validator("note")
    @classmethod
    def _note(cls, value: str) -> str:
        if len(value.strip()) < 3:
            raise ValueError("Napisz, co zmienić w znaku.")
        return value.strip()


class RoundIn(BaseModel):
    style: str = STYLES[0].key

    @field_validator("style")
    @classmethod
    def _style(cls, value: str) -> str:
        if value not in STYLE_PROMPTS:
            raise ValueError("Nie ma takiego stylu logo.")
        return value


class LogoIn(BaseModel):
    mark: str = Field(default="", max_length=40)
    layout: str = "beside"

    @field_validator("layout")
    @classmethod
    def _layout(cls, value: str) -> str:
        if value not in logo_art.LAYOUTS:
            raise ValueError("Nie ma takiego układu logo.")
        return value


def _router(prefix: str, owner_dependency) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=["logo"])
    owner_type = Annotated[Brand | BrandDraft, Depends(owner_dependency)]

    def _begin(request: Request, session: SessionDep, owner, **work: str) -> dict:
        context = request.app.state.jobs
        try:
            return logo.view(session, context.box, logo.begin(context, session, owner, **work))
        except JobError as error:
            raise HTTPException(409, str(error)) from error

    @router.get("")
    def get(owner: owner_type, session: SessionDep, box: SecretBoxDep) -> dict:
        return logo.view(session, box, logo.project_of(session, owner))

    @router.post("", status_code=status.HTTP_202_ACCEPTED)
    def propose(owner: owner_type, session: SessionDep, request: Request, data: RoundIn | None = None) -> dict:
        return _begin(request, session, owner, style=(data or RoundIn()).style)

    @router.post("/refine", status_code=status.HTTP_202_ACCEPTED)
    def refine(data: NoteIn, owner: owner_type, session: SessionDep, request: Request) -> dict:
        return _begin(request, session, owner, mark_id=data.mark, note=data.note)

    @router.get("/preview/{kind}")
    def preview(kind: str, owner: owner_type, session: SessionDep, request: Request,
                look: Annotated[LogoIn, Depends()]) -> Response:
        """Jedna wersja logo albo przykładowa grafika z tym logo (kind: graphic). Bez kosztów."""
        if kind != "graphic" and kind not in branding.LOGOS:
            raise HTTPException(404, "Nie ma takiej wersji logo.")
        data_dir = request.app.state.settings.data_dir
        try:
            subject = logo.subject_of(session, data_dir, owner)
            design = logo.design_of(logo.project_of(session, owner), look.mark, subject.name)

            def png(version: str) -> bytes:
                buffer = io.BytesIO()
                logo_art.version(version, subject.name, subject.font, subject.colors, design, look.layout,
                                 PREVIEW_WIDTH).picture.save(buffer, "PNG")
                return buffer.getvalue()

            if kind == "graphic":
                look_like = Brand(name="", niche="", colors={**DEFAULT_COLORS, **subject.colors})
                content = graphics.style_preview(look_like, {"heading": subject.font}, _layout_of(session, owner), SAMPLE_HEADLINE,
                                                 {version: io.BytesIO(png(version)) for version in ("main", "dark")})
            else:
                content = png(kind)
        except (JobError, LogoArtError) as error:
            raise HTTPException(409, str(error)) from error
        return Response(content, media_type="image/png", headers={"Cache-Control": "no-cache"})

    return router


def _layout_of(session: SessionDep, owner: Brand | BrandDraft) -> str:
    if isinstance(owner, Brand):
        return branding.kit_of(session, owner.id).graphic_layout
    return owner.choice.get("graphic_layout") or DEFAULT_LAYOUT


brand_router = _router("/api/brands/{brand_id}/logo", get_brand)
draft_router = _router("/api/first-wave/{draft_id}/logo", get_draft)


@brand_router.put("")
def apply(data: LogoIn, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Zapis wybranego logo: trzy wersje PNG i SVG zastępują dotychczasowe pliki w Brandingu."""
    data_dir, kit = request.app.state.settings.data_dir, branding.kit_of(session, brand.id)
    try:
        design = logo.design_of(logo.project_of(session, brand), data.mark, brand.name)
        branding.make_logo(data_dir, brand, kit, design, data.layout)
    except (JobError, LogoArtError) as error:
        raise HTTPException(409, str(error)) from error
    return branding.view(data_dir, brand, kit)


@brand_router.get("/files/{kind}.svg")
def vector(kind: str, brand: BrandDep, request: Request) -> FileResponse:
    path = branding.logo_path(request.app.state.settings.data_dir, brand.id, kind, ".svg") if kind in branding.LOGOS else None
    if not path:
        raise HTTPException(404, "Ta wersja logo nie ma pliku SVG.")
    return FileResponse(path, media_type="image/svg+xml", filename=f"logo-{kind}.svg")


router = APIRouter()
router.include_router(brand_router)
router.include_router(draft_router)
