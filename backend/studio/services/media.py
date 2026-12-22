"""Materiały marki: biblioteka plików do produkcji (zdjęcia, filmy, audio, dokumenty)."""

import shutil
from collections.abc import Iterable
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from PIL import Image, UnidentifiedImageError
from sqlmodel import Session, select

from studio.models import MediaAsset

KINDS = {"image": "Zdjęcia i grafiki", "video": "Filmy", "audio": "Audio", "document": "Dokumenty"}
EXTENSIONS = {
    "image": {".jpg", ".jpeg", ".png", ".webp", ".gif"},
    "video": {".mp4", ".mov", ".m4v", ".webm"},
    "audio": {".mp3", ".wav", ".m4a"},
    "document": {".pdf", ".docx", ".pptx", ".xlsx", ".txt", ".md"},
}
MEDIA_TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif",
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4", ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain; charset=utf-8", ".md": "text/markdown; charset=utf-8",
}
MAX_BYTES = 4 * 1024**3
CHUNK = 1024 * 1024
THUMB_SIDE = 480
MAX_TAGS = 12


class MediaError(ValueError):
    """Pliku nie da się dodać do biblioteki; komunikat jest dla użytkownika."""


def kind_of(filename: str) -> str:
    suffix = Path(filename).suffix.lower()
    for kind, suffixes in EXTENSIONS.items():
        if suffix in suffixes:
            return kind
    allowed = ", ".join(sorted(s.lstrip(".").upper() for group in EXTENSIONS.values() for s in group))
    raise MediaError(f"Tego rodzaju pliku nie dodasz do materiałów. Obsługiwane: {allowed}.")


def _matches(suffix: str, head: bytes) -> bool:
    """Sprawdza, czy początek pliku zgadza się z rozszerzeniem (plik nie udaje innego typu)."""
    if suffix in {".mp4", ".m4v", ".mov", ".m4a"}:
        return head[4:8] in {b"ftyp", b"moov", b"wide", b"mdat", b"free"}
    if suffix == ".webm":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    if suffix == ".mp3":
        return head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0)
    if suffix == ".wav":
        return head.startswith(b"RIFF") and head[8:12] == b"WAVE"
    if suffix == ".pdf":
        return head.startswith(b"%PDF")
    if suffix in {".docx", ".pptx", ".xlsx"}:
        return head.startswith(b"PK\x03\x04")
    if suffix in {".txt", ".md"}:
        return b"\x00" not in head
    return True  # obrazy sprawdza Pillow


def folder(data_dir: Path, brand_id: str) -> Path:
    return data_dir / "brands" / brand_id / "media"


def path_of(data_dir: Path, asset: MediaAsset) -> Path:
    return folder(data_dir, asset.brand_id) / asset.stored


def thumb_of(data_dir: Path, asset: MediaAsset) -> Path:
    return folder(data_dir, asset.brand_id) / "thumbs" / f"{Path(asset.stored).stem}.jpg"


def add(session: Session, data_dir: Path, brand_id: str, filename: str, source: BinaryIO) -> MediaAsset:
    name = Path(filename.replace("\\", "/")).name.strip()[:200] or "plik"
    kind = kind_of(name)
    suffix = Path(name).suffix.lower()
    target_dir = folder(data_dir, brand_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid4().hex}{suffix}"
    target = target_dir / stored
    size = 0
    try:
        with target.open("wb") as out:
            head = source.read(CHUNK)
            if not head:
                raise MediaError("Plik jest pusty.")
            if not _matches(suffix, head[:16]):
                raise MediaError(f"Zawartość pliku „{name}” nie pasuje do rozszerzenia {suffix}.")
            chunk = head
            while chunk:
                size += len(chunk)
                if size > MAX_BYTES:
                    raise MediaError("Plik jest za duży. Materiał może mieć najwyżej 4 GB.")
                out.write(chunk)
                chunk = source.read(CHUNK)
        asset = MediaAsset(brand_id=brand_id, kind=kind, filename=name, stored=stored, size=size)
        if kind == "image":
            _describe_image(target, thumb_of(data_dir, asset), asset)
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    session.add(asset)
    session.commit()
    session.refresh(asset)
    return asset


def _describe_image(path: Path, thumb: Path, asset: MediaAsset) -> None:
    try:
        with Image.open(path) as image:
            image.load()
            asset.width, asset.height = image.size
            preview = image.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise MediaError(f"Plik „{asset.filename}” nie jest poprawnym obrazem.") from error
    preview.thumbnail((THUMB_SIDE, THUMB_SIDE))
    thumb.parent.mkdir(parents=True, exist_ok=True)
    preview.save(thumb, "JPEG", quality=85)


def clean_tags(tags: Iterable[str]) -> list[str]:
    seen: list[str] = []
    for tag in tags:
        tag = " ".join(str(tag).lower().split())[:30].lstrip("#")
        if tag and tag not in seen:
            seen.append(tag)
    return seen[:MAX_TAGS]


def assets_of(session: Session, brand_id: str, kind: str = "", query: str = "") -> list[MediaAsset]:
    statement = select(MediaAsset).where(MediaAsset.brand_id == brand_id).order_by(MediaAsset.created_at.desc())
    if kind:
        statement = statement.where(MediaAsset.kind == kind)
    assets = list(session.exec(statement).all())
    words = query.lower().split()
    if words:
        assets = [a for a in assets
                  if all(w in f"{a.filename} {a.description} {' '.join(a.tags)}".lower() for w in words)]
    return assets


def remove(session: Session, data_dir: Path, asset: MediaAsset) -> None:
    path_of(data_dir, asset).unlink(missing_ok=True)
    thumb_of(data_dir, asset).unlink(missing_ok=True)
    for copy in (folder(data_dir, asset.brand_id) / "podglad").glob(f"{Path(asset.stored).stem}.*"):  # kopie z edytora wideo
        copy.unlink()
    session.delete(asset)
    session.commit()


def free_space(data_dir: Path) -> int:
    return shutil.disk_usage(data_dir).free
