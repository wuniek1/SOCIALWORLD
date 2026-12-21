"""Branding marki: logo w trzech wersjach i fonty (z listy albo z własnego pliku)."""

import io
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from sqlmodel import Session

from studio.catalog.fonts import FONTS
from studio.models import Brand, BrandKit

LOGOS = {"main": "Logo główne", "dark": "Logo na ciemne tło", "icon": "Sygnet (ikona)"}
FONT_ROLES = {"heading": "Nagłówki", "body": "Tekst"}
MAX_LOGO_BYTES = 15 * 1024 * 1024
MAX_FONT_BYTES = 10 * 1024 * 1024
MAX_LOGO_SIDE = 2000
FONT_SIGNATURES = {b"\x00\x01\x00\x00": ".ttf", b"true": ".ttf", b"OTTO": ".otf"}


class BrandingError(ValueError):
    """Plik nie nadaje się do brandingu; komunikat jest dla użytkownika."""


def folder(data_dir: Path, brand_id: str) -> Path:
    return data_dir / "brands" / brand_id / "branding"


def logo_path(data_dir: Path, brand_id: str, kind: str) -> Path | None:
    path = folder(data_dir, brand_id) / f"logo-{kind}.png"
    return path if path.is_file() else None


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
    picture.thumbnail((MAX_LOGO_SIDE, MAX_LOGO_SIDE))
    target = folder(data_dir, brand_id)
    target.mkdir(parents=True, exist_ok=True)
    picture.save(target / f"logo-{kind}.png")


def remove_logo(data_dir: Path, brand_id: str, kind: str) -> None:
    path = logo_path(data_dir, brand_id, kind)
    if path:
        path.unlink()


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


def remove_font(data_dir: Path, kit: BrandKit, role: str) -> None:
    name = getattr(kit, f"{role}_file")
    if name:
        (folder(data_dir, kit.brand_id) / name).unlink(missing_ok=True)
        setattr(kit, f"{role}_file", "")
        setattr(kit, f"{role}_font", "")


def view(data_dir: Path, brand: Brand, kit: BrandKit) -> dict:
    return {
        "colors": brand.colors,
        "logos": [{"kind": kind, "label": label, "present": logo_path(data_dir, brand.id, kind) is not None}
                  for kind, label in LOGOS.items()],
        "fonts": [{"role": role, "label": label, "name": getattr(kit, f"{role}_font"),
                   "own_file": bool(getattr(kit, f"{role}_file"))} for role, label in FONT_ROLES.items()],
        "font_choices": list(FONTS),
        "voice": {"id": kit.voice_id, "name": kit.voice_name},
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
    return lines
