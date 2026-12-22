"""Zdjęcia profilowe kont. Adresy z Instagrama i TikToka wygasają po kilku dniach, dlatego małą kopię trzymamy
na dysku marki. Nazwa pliku wynika z adresu zdjęcia, więc to samo konto na różnych listach ma jeden plik."""

import hashlib
import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlmodel import Session, select

from studio.models import Channel, CompetitorCandidate, Partner
from studio.security import public_https

ACCOUNTS = {"channel": Channel, "candidate": CompetitorCandidate, "partner": Partner}
SIDE = 96
MAX_BYTES = 5 * 1024 * 1024
TIMEOUT_SECONDS = 5.0
PARALLEL = 8


def _path(data_dir: Path, brand_id: str, url: str) -> Path:
    """Parametry adresu to tylko podpis z datą ważności, więc nie wpływają na nazwę."""
    name = hashlib.sha256(url.split("?")[0].encode()).hexdigest()[:32]
    return data_dir / "brands" / brand_id / "avatars" / f"{name}.jpg"


def _download(http: httpx.Client, url: str) -> bytes | None:
    if not public_https(url):
        return None
    try:
        with http.stream("GET", url, timeout=TIMEOUT_SECONDS) as response:
            if response.status_code != httpx.codes.OK:
                return None
            content = bytearray()
            for chunk in response.iter_bytes():
                content += chunk
                if len(content) > MAX_BYTES:
                    return None
            return bytes(content)
    except httpx.HTTPError:
        return None


def picture(http: httpx.Client, data_dir: Path, brand_id: str, url: str) -> Path | None:
    """Kopia zdjęcia z dysku, a gdy jej nie ma, pobrana teraz. None: konto pokaże inicjał."""
    path = _path(data_dir, brand_id, url)
    if path.is_file():
        return path
    content = _download(http, url)
    if content is None:
        return None
    try:
        with Image.open(io.BytesIO(content)) as image:
            copy = io.BytesIO()
            ImageOps.fit(image.convert("RGB"), (SIDE, SIDE)).save(copy, "JPEG", quality=88)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(copy.getvalue())
    return path


def refresh(session: Session, http: httpx.Client, data_dir: Path, brand_id: str, channels: list[Channel]) -> None:
    """Po odświeżeniu kont: zapisuje ich zdjęcia i usuwa te, których żadne konto marki już nie używa."""
    urls = {channel.thumbnail_url for channel in channels if channel.thumbnail_url}
    with ThreadPoolExecutor(PARALLEL) as pool:
        list(pool.map(lambda url: picture(http, data_dir, brand_id, url), urls))
    used = {_path(data_dir, brand_id, url).name for model in ACCOUNTS.values()
            for url in session.exec(select(model.thumbnail_url).where(model.brand_id == brand_id)) if url}
    for path in (data_dir / "brands" / brand_id / "avatars").glob("*.jpg"):
        if path.name not in used:
            path.unlink(missing_ok=True)
