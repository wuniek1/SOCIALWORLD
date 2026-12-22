"""Własne nagrania w rolce: człowiek wybiera scenę, nagranie z Materiałów, początek i koniec oraz to, czy zostaje dźwięk.

Z oryginalnym dźwiękiem scena trwa tyle, ile wybrany fragment, a lektor w niej milczy. Bez dźwięku nagranie jest obrazem
pod lektorem i trwa tyle, ile jego zdanie. Wybór żyje w projekcie, a po zaplanowaniu rolki także w jej scenie.
"""

from pathlib import Path

from sqlmodel import Session

from studio.models import MediaAsset, ProductionItem
from studio.services import media, montage

MIN_SECONDS, MAX_SECONDS = 1.0, 60.0


class RecordingError(ValueError):
    """Tego fragmentu nie da się użyć; komunikat jest dla użytkownika."""


def of(item: ProductionItem, scene: int) -> dict | None:
    return (item.recordings or {}).get(str(scene))


def choose(session: Session, data_dir: Path, item: ProductionItem, scene: int, asset_id: int, start: float, end: float,
           sound: bool) -> dict:
    if not 0 <= scene < len(item.content.get("script", [])):
        raise RecordingError("Nie ma takiej sceny.")
    asset = session.get(MediaAsset, asset_id)
    if asset is None or asset.brand_id != item.brand_id or asset.kind != "video":
        raise RecordingError("Wybierz film z Materiałów tej marki.")
    try:
        length, has_sound = montage.probe(media.path_of(data_dir, asset))
    except montage.MontageError as error:
        raise RecordingError(str(error)) from error
    if start >= length:
        raise RecordingError(f"To nagranie ma {length:.1f} s. Wybierz wcześniejszy początek.".replace(".", ",", 1))
    end = min(end, length)
    if not MIN_SECONDS <= end - start <= MAX_SECONDS:
        raise RecordingError(f"Wybierz fragment od {MIN_SECONDS:.0f} do {MAX_SECONDS:.0f} s.")
    if sound and not has_sound:
        raise RecordingError("To nagranie nie ma dźwięku. Odznacz oryginalny dźwięk, a pod obrazem zostanie lektor.")
    chosen = {"asset_id": asset_id, "start": round(start, 2), "end": round(end, 2), "sound": sound}
    item.recordings = {**(item.recordings or {}), str(scene): chosen}
    session.add(item)
    return chosen


def forget(session: Session, item: ProductionItem, scene: int | None = None) -> None:
    """Usuwa wybór jednej sceny albo wszystkich, gdy agenci piszą scenariusz od nowa."""
    item.recordings = {} if scene is None else {
        key: value for key, value in (item.recordings or {}).items() if key != str(scene)}
    session.add(item)


def speaks(scene: dict) -> bool:
    """Scena, w której słychać nagranie zamiast lektora."""
    return bool((scene.get("recording") or {}).get("sound"))


def length(scene: dict) -> float:
    """Ile scena trwa w gotowej rolce. scene["duration"] to zawsze czas zdania lektora."""
    if speaks(scene):
        return round(scene["recording"]["end"] - scene["recording"]["start"], 3)
    return scene["duration"]
