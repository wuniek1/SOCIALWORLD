"""Branding marki: kolory, logo i fonty."""

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from studio.api.deps import BrandDep, SecretBoxDep, SessionDep, connected_secret
from studio.catalog.design import Tuning
from studio.catalog.layouts import LAYOUTS
from studio.catalog.voice import VoiceSettings
from studio.models import now
from studio.schemas import COLOR_KEYS, HEX_COLOR
from studio.services import branding, costs, graphics, llm, usage
from studio.services import design_proposal as design_proposal_service
from studio.services.ai import AIError
from studio.services.branding import BrandingError
from studio.services.elevenlabs import ElevenLabsClient, ElevenLabsError
from studio.services.montage import CAPTION_STYLES
from studio.services.motion import MOTION_STYLES

PREVIEW_TEXT = "Cześć! Tu {brand}. Tak brzmi lektor naszych rolek: wyraźnie, z energią i bez pośpiechu."

router = APIRouter(prefix="/api/brands/{brand_id}/branding", tags=["branding"])


class StyleIn(BaseModel):
    colors: dict[str, str]
    heading_font: str = Field(default="", max_length=60)
    body_font: str = Field(default="", max_length=60)


class StyleChoiceIn(BaseModel):
    style: str = Field(max_length=20)


class StyleNoteIn(BaseModel):
    note: str = Field(default="", max_length=1500)


class VoiceIn(BaseModel):
    voice_id: str = Field(default="", max_length=64)
    voice_name: str = Field(default="", max_length=120)


def _data(request: Request):
    return request.app.state.settings.data_dir


def _view(request: Request, session: SessionDep, brand) -> dict:
    return branding.view(_data(request), brand, branding.kit_of(session, brand.id))


async def _read(file: UploadFile, limit: int) -> bytes:
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, f"Plik jest za duży. Najwięcej {limit // (1024 * 1024)} MB.")
    return content


@router.get("")
def get_branding(brand: BrandDep, session: SessionDep, request: Request) -> dict:
    return _view(request, session, brand)


@router.put("")
def save_style(data: StyleIn, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    if set(data.colors) - COLOR_KEYS or not all(HEX_COLOR.match(color) for color in data.colors.values()):
        raise HTTPException(422, "Kolor musi mieć postać #RRGGBB.")
    kit = branding.kit_of(session, brand.id)
    try:
        branding.set_fonts(kit, data.heading_font.strip(), data.body_font.strip())
    except BrandingError as error:
        raise HTTPException(422, str(error)) from error
    brand.colors = data.colors
    brand.updated_at = now()
    session.add_all([brand, kit])
    session.commit()
    return _view(request, session, brand)


@router.put("/logos/{kind}")
async def upload_logo(kind: str, file: UploadFile, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    try:
        branding.save_logo(_data(request), brand.id, kind, await _read(file, branding.MAX_LOGO_BYTES))
    except BrandingError as error:
        raise HTTPException(422, str(error)) from error
    return _view(request, session, brand)


@router.get("/logos/{kind}")
def logo(kind: str, brand: BrandDep, request: Request) -> FileResponse:
    path = branding.logo_path(_data(request), brand.id, kind) if kind in branding.LOGOS else None
    if not path:
        raise HTTPException(404, "Tej wersji logo nie wgrano.")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-cache"})


@router.delete("/logos/{kind}")
def delete_logo(kind: str, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    if kind not in branding.LOGOS:
        raise HTTPException(404, "Nie ma takiej wersji logo.")
    branding.remove_logo(_data(request), brand.id, kind)
    return _view(request, session, brand)


@router.put("/fonts/{role}")
async def upload_font(role: str, file: UploadFile, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    kit = branding.kit_of(session, brand.id)
    try:
        branding.save_font(_data(request), kit, role, file.filename or "", await _read(file, branding.MAX_FONT_BYTES))
    except BrandingError as error:
        raise HTTPException(422, str(error)) from error
    session.add(kit)
    session.commit()
    return _view(request, session, brand)


@router.delete("/fonts/{role}")
def delete_font(role: str, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    if role not in branding.FONT_ROLES:
        raise HTTPException(404, "Nie ma takiej roli fontu.")
    kit = branding.kit_of(session, brand.id)
    branding.remove_font(_data(request), kit, role)
    session.add(kit)
    session.commit()
    return _view(request, session, brand)


@router.get("/voices")
def voices(brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep) -> list[dict]:
    """Głosy z konta ElevenLabs do wyboru lektora marki."""
    secret = connected_secret(session, box, "elevenlabs")
    if secret is None:
        raise HTTPException(409, "Podłącz ElevenLabs w Integracjach, żeby wybrać głos lektora.")
    try:
        with request.app.state.http() as http:
            return ElevenLabsClient(secret, http).voices()
    except ElevenLabsError as error:
        raise HTTPException(422, str(error)) from error


@router.put("/voice")
def save_voice(data: VoiceIn, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    kit = branding.kit_of(session, brand.id)
    kit.voice_id, kit.voice_name = data.voice_id.strip(), data.voice_name.strip()
    session.add(kit)
    session.commit()
    return _view(request, session, brand)


@router.put("/style-note")
def save_style_note(data: StyleNoteIn, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    kit = branding.kit_of(session, brand.id)
    kit.style_note = data.note.strip()
    session.add(kit)
    session.commit()
    return _view(request, session, brand)


@router.post("/style-images")
async def upload_style_image(file: UploadFile, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    try:
        branding.save_style_image(_data(request), brand.id, await _read(file, branding.MAX_LOGO_BYTES))
    except BrandingError as error:
        raise HTTPException(422, str(error)) from error
    return _view(request, session, brand)


@router.get("/style-images/{name}")
def style_image(name: str, brand: BrandDep, request: Request) -> FileResponse:
    path = branding.style_image(_data(request), brand.id, name)
    if not path:
        raise HTTPException(404, "Nie ma takiego wzorca.")
    return FileResponse(path, media_type="image/jpeg")


@router.delete("/style-images/{name}")
def delete_style_image(name: str, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    branding.remove_style_image(_data(request), brand.id, name)
    return _view(request, session, brand)


@router.put("/caption-style")
def save_caption_style(data: StyleChoiceIn, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    if data.style not in CAPTION_STYLES:
        raise HTTPException(422, "Nie ma takiego stylu napisów.")
    kit = branding.kit_of(session, brand.id)
    kit.caption_style = data.style
    session.add(kit)
    session.commit()
    return _view(request, session, brand)


@router.get("/caption-preview/{style}")
def caption_preview(style: str, brand: BrandDep, session: SessionDep, request: Request) -> Response:
    try:
        content = branding.caption_preview(_data(request), brand, branding.kit_of(session, brand.id), style)
    except BrandingError as error:
        raise HTTPException(404, str(error)) from error
    return Response(content, media_type="image/png", headers={"Cache-Control": "no-cache"})


@router.put("/layout")
def save_layout(data: StyleChoiceIn, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    if data.style not in LAYOUTS:
        raise HTTPException(422, "Nie ma takiego układu grafik.")
    kit = branding.kit_of(session, brand.id)
    kit.graphic_layout = data.style
    session.add(kit)
    session.commit()
    return _view(request, session, brand)


@router.get("/layout-preview/{layout}")
def layout_preview(layout: str, brand: BrandDep, session: SessionDep, request: Request) -> Response:
    if layout not in LAYOUTS:
        raise HTTPException(404, "Nie ma takiego układu grafik.")
    return Response(graphics.layout_preview(session, _data(request), brand, layout), media_type="image/png",
                    headers={"Cache-Control": "no-cache"})


@router.put("/motion")
def save_motion(data: StyleChoiceIn, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    if data.style not in MOTION_STYLES:
        raise HTTPException(422, "Nie ma takiej animacji.")
    kit = branding.kit_of(session, brand.id)
    kit.motion_style = data.style
    session.add(kit)
    session.commit()
    return _view(request, session, brand)


@router.put("/tuning")
def save_tuning(data: Tuning, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    kit = branding.kit_of(session, brand.id)
    kit.tuning = data.model_dump()
    session.add(kit)
    session.commit()
    return _view(request, session, brand)


class DesignIn(BaseModel):
    graphic_layout: str = Field(max_length=20)
    caption_style: str = Field(max_length=20)
    motion_style: str = Field(max_length=20)
    tuning: Tuning


@router.post("/proposal")
def design_proposal(brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep) -> dict:
    """Grafik proponuje układ, napisy, animację i dostrojenie dla marki; nic nie zmienia bez zatwierdzenia."""
    problem = llm.missing(session, box, brand.id, ["graphic_designer"])
    if problem:
        raise HTTPException(409, problem)
    try:
        with request.app.state.http() as http:
            designer, model = llm.brain_for(session, box, http, brand.id, "graphic_designer")
            return design_proposal_service.propose(session, brand, designer, model)
    except AIError as error:
        raise HTTPException(422, str(error)) from error


@router.put("/design")
def save_design(data: DesignIn, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    """Zatwierdzenie propozycji: cały zestaw stylu marki naraz."""
    if data.graphic_layout not in LAYOUTS or data.caption_style not in CAPTION_STYLES \
            or data.motion_style not in MOTION_STYLES:
        raise HTTPException(422, "Nieznany styl.")
    kit = branding.kit_of(session, brand.id)
    kit.graphic_layout, kit.caption_style, kit.motion_style = data.graphic_layout, data.caption_style, data.motion_style
    kit.tuning = data.tuning.model_dump()
    session.add(kit)
    session.commit()
    return _view(request, session, brand)


@router.put("/voice-settings")
def save_voice_settings(data: VoiceSettings, brand: BrandDep, session: SessionDep, request: Request) -> dict:
    kit = branding.kit_of(session, brand.id)
    kit.voice_settings = data.model_dump()
    session.add(kit)
    session.commit()
    return _view(request, session, brand)


@router.post("/voice-preview")
def voice_preview(data: VoiceSettings, brand: BrandDep, session: SessionDep, request: Request,
                  box: SecretBoxDep) -> Response:
    """Krótka próbka lektora marki z podanymi ustawieniami (płatna jak zwykły lektor, kilkadziesiąt znaków)."""
    secret = connected_secret(session, box, "elevenlabs")
    if secret is None:
        raise HTTPException(409, "Podłącz ElevenLabs w Integracjach, żeby odsłuchać lektora.")
    costs.ensure_budget(session, brand.id)
    kit = branding.kit_of(session, brand.id)
    text = PREVIEW_TEXT.format(brand=brand.name)
    try:
        with request.app.state.http() as http:
            voices = ElevenLabsClient(secret, http)
            voice_id = kit.voice_id or next(iter(v["id"] for v in voices.voices()), "")
            if not voice_id:
                raise HTTPException(409, "Konto ElevenLabs nie ma żadnego głosu.")
            audio, _ = voices.speak(text, voice_id, data.model_dump())
    except ElevenLabsError as error:
        raise HTTPException(422, str(error)) from error
    usage.record_units(session, brand.id, "elevenlabs", "voice_preview", len(text), model="tts")
    session.commit()
    return Response(audio, media_type="audio/mpeg")
