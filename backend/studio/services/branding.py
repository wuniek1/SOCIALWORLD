"""Branding marki: logo w trzech wersjach, fonty (z listy albo z własnego pliku) i styl wizualny ze wzorcami."""

import io
import re
import secrets
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from sqlmodel import Session

from studio.catalog.design import Tuning
from studio.catalog.fonts import FONTS, font_file
from studio.catalog.layouts import LAYOUTS
from studio.catalog.voice import VOICE_PRESETS, VoiceSettings
from studio.models import Brand, BrandKit
from studio.services import logo_art
from studio.services.montage import CAPTION_STYLES, caption_image, caption_style
from studio.services.motion import MOTION_STYLES

LOGOS = {"main": "Logo główne", "dark": "Logo na ciemne tło", "icon": "Sygnet (ikona)"}
FONT_ROLES = {"heading": "Nagłówki", "body": "Tekst"}
MAX_LOGO_BYTES = 15 * 1024 * 1024
MAX_FONT_BYTES = 10 * 1024 * 1024
MAX_LOGO_SIDE = 2000
ICON_SIDE = 1024
WIDE_EMBLEM, WIDEST_EMBLEM = 1.8, 8  # szerokość do wysokości: od kiedy logo zastępuje nazwę i do kiedy jest czytelne
MAX_STYLE_IMAGES = 8
PREVIEW_WORDS = ["Twoje", "espresso", "jest", "kwaśne?"]
STYLE_SIDE = 1536
STYLE_REFERENCES = 4  # tyle wzorców dostaje generator obrazów: więcej podnosi koszt, a styl i tak jest czytelny
STYLE_NAME = re.compile(r"^styl-[0-9a-f]{8}\.jpg$")
FONT_SIGNATURES = {b"\x00\x01\x00\x00": ".ttf", b"true": ".ttf", b"OTTO": ".otf"}


class BrandingError(ValueError):
    """Plik nie nadaje się do brandingu; komunikat jest dla użytkownika."""


def folder(data_dir: Path, brand_id: str) -> Path:
    return data_dir / "brands" / brand_id / "branding"


def logo_file(data_dir: Path, brand_id: str, kind: str, suffix: str = ".png") -> Path:
    return folder(data_dir, brand_id) / f"logo-{kind}{suffix}"


def logo_path(data_dir: Path, brand_id: str, kind: str, suffix: str = ".png") -> Path | None:
    """Plik logo, jeśli jest. SVG ma tylko logo z kreatora, bo wgrane pliki zapisujemy jako PNG."""
    path = logo_file(data_dir, brand_id, kind, suffix)
    return path if path.is_file() else None


def emblem(data_dir: Path, brand_id: str) -> dict | None:
    """Logo przy nazwie marki w menu i na listach. whole: poziome logo z nazwą, które zastępuje cały napis.

    Sygnet ma pierwszeństwo, chyba że został z kreatora, a logo główne wgrano później z pliku.
    """
    main, icon = (logo_path(data_dir, brand_id, kind) for kind in ("main", "icon"))
    outdated = icon and main and logo_path(data_dir, brand_id, "icon", ".svg") and not logo_path(data_dir, brand_id, "main", ".svg")
    path = main if outdated else icon or main
    if not path:
        return None
    with Image.open(path) as picture:
        ratio = picture.width / picture.height
    if ratio > WIDEST_EMBLEM:
        return None  # w wysokości menu byłoby nieczytelne
    return {"kind": "main" if path == main else "icon", "whole": path == main and ratio >= WIDE_EMBLEM,
            "version": path.stat().st_mtime_ns // 1_000_000}


def kit_of(session: Session, brand_id: str) -> BrandKit:
    return session.get(BrandKit, brand_id) or BrandKit(brand_id=brand_id)


def save_logo(data_dir: Path, brand_id: str, kind: str, content: bytes) -> None:
    """Logo zapisujemy zawsze jako PNG: ujednolicony format i bez danych ukrytych w oryginalnym pliku."""
    if kind not in LOGOS:
        raise BrandingError("Nie ma takiej wersji logo.")
    if len(content) > MAX_LOGO_BYTES:
        raise BrandingError("Plik jest za duży. Logo może mieć najwyżej 15 MB.")
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.load()
            picture = image.convert("RGBA")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise BrandingError("To nie jest obraz. Wgraj logo jako PNG (najlepiej z przezroczystym tłem), "
                            "JPG albo WebP.") from error
    _save_png(data_dir, brand_id, kind, picture)


def make_logo(data_dir: Path, brand: Brand, kit: BrandKit, design: logo_art.Design, layout: str = "beside") -> None:
    """Trzy wersje logo w kolorach marki. Bez znaku zostaje nazwa złożona fontem marki, a na sygnecie jej litera."""
    font = font_path(data_dir, kit, "heading") or font_file(FONTS[0], "heading")
    for kind in LOGOS:
        width = ICON_SIDE if kind == "icon" else MAX_LOGO_SIDE
        version = logo_art.version(kind, brand.name, font, brand.colors, design, layout, width)
        _save_png(data_dir, brand.id, kind, version.picture)
        logo_file(data_dir, brand.id, kind, ".svg").write_text(version.svg, encoding="utf-8")


def _save_png(data_dir: Path, brand_id: str, kind: str, picture: Image.Image) -> None:
    picture.thumbnail((MAX_LOGO_SIDE, MAX_LOGO_SIDE))
    remove_logo(data_dir, brand_id, kind)
    target = logo_file(data_dir, brand_id, kind)
    target.parent.mkdir(parents=True, exist_ok=True)
    picture.save(target)


def style_images(data_dir: Path, brand_id: str) -> list[Path]:
    """Wzorce stylu wizualnego marki, od najstarszego."""
    return sorted(folder(data_dir, brand_id).glob("styl-*.jpg"), key=lambda path: (path.stat().st_mtime, path.name))


def style_image(data_dir: Path, brand_id: str, name: str) -> Path | None:
    path = folder(data_dir, brand_id) / name
    return path if STYLE_NAME.match(name) and path.is_file() else None


def save_style_image(data_dir: Path, brand_id: str, content: bytes) -> str:
    """Wzorzec zapisujemy jako JPG (najdłuższy bok do 1536 px): lżejszy dla generatora i bez metadanych."""
    if len(style_images(data_dir, brand_id)) >= MAX_STYLE_IMAGES:
        raise BrandingError(f"Marka ma już {MAX_STYLE_IMAGES} wzorców. Usuń jeden, żeby dodać nowy.")
    if len(content) > MAX_LOGO_BYTES:
        raise BrandingError("Plik jest za duży. Wzorzec może mieć najwyżej 15 MB.")
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.load()
            picture = image.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise BrandingError("To nie jest obraz. Wgraj JPG, PNG albo WebP.") from error
    picture.thumbnail((STYLE_SIDE, STYLE_SIDE))
    target = folder(data_dir, brand_id)
    target.mkdir(parents=True, exist_ok=True)
    name = f"styl-{secrets.token_hex(4)}.jpg"
    picture.save(target / name, quality=90)
    return name


def remove_style_image(data_dir: Path, brand_id: str, name: str) -> None:
    path = style_image(data_dir, brand_id, name)
    if path:
        path.unlink()


def style_references(data_dir: Path, brand_id: str) -> list[bytes]:
    return [path.read_bytes() for path in style_images(data_dir, brand_id)[:STYLE_REFERENCES]]


def voice_settings_of(kit: BrandKit) -> VoiceSettings:
    return VoiceSettings.model_validate(kit.voice_settings or {})


def tuning_of(kit: BrandKit) -> Tuning:
    return Tuning.model_validate(kit.tuning or {})


def caption_preview(data_dir: Path, brand: Brand, kit: BrandKit, style_key: str) -> bytes:
    """Podgląd stylu napisów fontem i kolorami marki na ciemnym tle (jak w kadrze rolki)."""
    if style_key not in CAPTION_STYLES:
        raise BrandingError("Nie ma takiego stylu napisów.")
    style = caption_style(style_key, tuning_of(kit))
    caption = caption_image(PREVIEW_WORDS[:style.words], 1080, font_path(data_dir, kit, "heading"), style, active=1,
                            accent=brand.colors.get("accent", ""), panel=brand.colors.get("primary", ""))
    background = Image.new("RGB", (1080, 420), (58, 52, 48))
    gradient = Image.linear_gradient("L").resize((1080, 420)).convert("RGB")
    background = Image.blend(background, gradient, 0.25)
    background.paste(caption, (0, (420 - caption.height) // 2), caption)
    buffer = io.BytesIO()
    background.save(buffer, "PNG")
    return buffer.getvalue()


def remove_logo(data_dir: Path, brand_id: str, kind: str) -> None:
    for suffix in (".png", ".svg"):
        logo_file(data_dir, brand_id, kind, suffix).unlink(missing_ok=True)


def set_fonts(kit: BrandKit, heading: str, body: str) -> None:
    """Font z listy; rola z wgranym plikiem zachowuje swój font."""
    for role, name in (("heading", heading), ("body", body)):
        if getattr(kit, f"{role}_file"):
            continue
        if name and name not in FONTS:
            raise BrandingError("Wybierz font z listy albo wgraj własny plik.")
        setattr(kit, f"{role}_font", name)


def save_font(data_dir: Path, kit: BrandKit, role: str, filename: str, content: bytes) -> None:
    if role not in FONT_ROLES:
        raise BrandingError("Nie ma takiej roli fontu.")
    if len(content) > MAX_FONT_BYTES:
        raise BrandingError("Plik jest za duży. Font może mieć najwyżej 10 MB.")
    suffix = FONT_SIGNATURES.get(content[:4])
    if not suffix:
        raise BrandingError("To nie jest plik fontu. Wgraj font w formacie TTF albo OTF.")
    target = folder(data_dir, kit.brand_id)
    target.mkdir(parents=True, exist_ok=True)
    remove_font(data_dir, kit, role)
    (target / f"font-{role}{suffix}").write_bytes(content)
    setattr(kit, f"{role}_file", f"font-{role}{suffix}")
    setattr(kit, f"{role}_font", Path(filename).stem.replace("_", " ").replace("-", " ").strip()[:60] or "Własny font")


def font_path(data_dir: Path, kit: BrandKit, role: str) -> Path | None:
    """Plik fontu marki do grafik i napisów: wgrany przez użytkownika albo font z listy."""
    own = getattr(kit, f"{role}_file")
    return folder(data_dir, kit.brand_id) / own if own else font_file(getattr(kit, f"{role}_font"), role)


def remove_font(data_dir: Path, kit: BrandKit, role: str) -> None:
    name = getattr(kit, f"{role}_file")
    if name:
        (folder(data_dir, kit.brand_id) / name).unlink(missing_ok=True)
        setattr(kit, f"{role}_file", "")
        setattr(kit, f"{role}_font", "")


def view(data_dir: Path, brand: Brand, kit: BrandKit) -> dict:
    return {
        "colors": brand.colors,
        "logos": [{"kind": kind, "label": label, "present": logo_path(data_dir, brand.id, kind) is not None,
                   "vector": logo_path(data_dir, brand.id, kind, ".svg") is not None}
                  for kind, label in LOGOS.items()],
        "fonts": [{"role": role, "label": label, "name": getattr(kit, f"{role}_font"),
                   "own_file": bool(getattr(kit, f"{role}_file"))} for role, label in FONT_ROLES.items()],
        "font_choices": list(FONTS),
        "voice": {"id": kit.voice_id, "name": kit.voice_name, "settings": voice_settings_of(kit).model_dump(),
                  "presets": [{"key": key, "label": label, "description": description, "settings": preset.model_dump()}
                              for key, (label, description, preset) in VOICE_PRESETS.items()]},
        "graphic_layout": kit.graphic_layout,
        "graphic_layouts": [{"key": key, "label": layout.label, "description": layout.description}
                            for key, layout in LAYOUTS.items()],
        "motion_style": kit.motion_style,
        "motion_styles": [{"key": key, "label": style.label, "description": style.description}
                          for key, style in MOTION_STYLES.items()],
        "tuning": tuning_of(kit).model_dump(),
        "caption_style": kit.caption_style,
        "caption_styles": [{"key": key, "label": style.label, "description": style.description}
                           for key, style in CAPTION_STYLES.items()],
        "style": {"note": kit.style_note, "images": [path.name for path in style_images(data_dir, brand.id)],
                  "max_images": MAX_STYLE_IMAGES},
    }


def describe(brand: Brand, kit: BrandKit) -> list[str]:
    """Kolory i fonty marki dla agentów."""
    labels = {"primary": "główny", "secondary": "tło", "accent": "akcent"}
    lines = []
    if brand.colors:
        lines.append("Kolory: " + ", ".join(f"{labels.get(k, k)} {v}" for k, v in brand.colors.items()) + ".")
    fonts = [f"{FONT_ROLES[r].lower()} {getattr(kit, f'{r}_font')}" for r in FONT_ROLES if getattr(kit, f"{r}_font")]
    if fonts:
        lines.append("Fonty: " + ", ".join(fonts) + ".")
    if kit.style_note:
        lines.append(f"Styl wizualny (obowiązuje w każdej grafice i ujęciu wideo): {kit.style_note}")
    return lines
