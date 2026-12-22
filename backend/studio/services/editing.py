"""Zapis montażu rolki: ujęcia, lektor, warstwy, napisy i muzyka na osi czasu.

Rolka Załogi i rolka poprawiona przez człowieka to ten sam zapis (Edit) i ten sam montaż. crew() układa go z planu wideo,
a edytor zapisuje swoją wersję w planie pod kluczem "edit". Czasy są w sekundach, miejsca i rozmiary w ułamkach kadru.
"""

import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlmodel import Session

from studio.catalog.design import uppercase
from studio.catalog.editing import (
    CUT_AFTER,
    CUT_EVERY,
    DRIFT,
    EFFECTS,
    ENTRANCE_SECONDS,
    ENTRANCES,
    FRAMES,
    LOOKS,
    MOTIONS,
    PUNCH_IN,
    SLIDE,
    TEXT_COLORS,
    TRANSITION_SECONDS,
    TRANSITIONS,
)
from studio.models import Brand, MediaAsset, ProductionItem, ProductionVideo
from studio.services import branding, diagnostics, media, montage, recordings
from studio.services.jobs import JobContext

MAX_SECONDS = 1800
MIN_LENGTH = 0.2
VOICE_LEVEL = -16.0  # LUFS nagrania, gdy rolka nie ma lektora, do którego można je wyrównać
END_PAUSE = 0.6  # cisza po ostatnim słowie lektora
PREVIEWS = "podglad"
_copying: set[Path] = set()
Text = Annotated[str, Field(max_length=2000)]
Id = Annotated[str, Field(min_length=1, max_length=40)]
Seconds = Annotated[float, Field(ge=0, le=MAX_SECONDS)]
Length = Annotated[float, Field(ge=MIN_LENGTH, le=MAX_SECONDS)]
Share = Annotated[float, Field(ge=0, le=1)]


class EditError(ValueError):
    """Tego montażu nie da się zapisać; komunikat jest dla użytkownika."""


class _Part(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Clip(_Part):
    """Ujęcie na głównej ścieżce. Ujęcia idą jedno po drugim, więc ich miejsce wynika z długości."""

    id: Id
    source: str = Field(pattern=r"^(scene|material):\d{1,9}$")
    start: Seconds = 0
    length: Length
    zoom: float = Field(default=1, ge=1, le=4)
    x: Share = 0.5
    y: Share = 0.5
    effect: Literal[*EFFECTS] = "none"
    motion: Literal[*MOTIONS] = "none"
    transition: Literal[*TRANSITIONS] = "cut"
    volume: float = Field(default=0, ge=0, le=2)


class Speech(_Part):
    """Fragment nagrania lektora. text zmienia tylko napisy, a nie głos."""

    id: Id
    clip: str = Field(max_length=40)
    at: Seconds
    start: Seconds
    end: Seconds
    text: Text = ""

    @model_validator(mode="after")
    def _ordered(self):
        if self.end <= self.start:
            raise ValueError("Fragment lektora musi mieć długość.")
        return self


class Layer(_Part):
    """Warstwa nad ujęciami. clip: ujęcie, z którym się przesuwa. length puste: do końca rolki.
    width: szerokość warstwy, a w tekście szerokość, w której się łamie."""

    id: Id
    kind: Literal["text", "image", "video"]
    clip: str = Field(default="", max_length=40)
    at: Seconds = 0
    length: Length | None = None
    x: float = Field(default=0.5, ge=-0.5, le=1.5)
    y: float = Field(default=0.5, ge=-0.5, le=1.5)
    width: float = Field(default=0.5, ge=0.03, le=2)
    opacity: Share = 1
    enter: Literal[*ENTRANCES] = "none"
    source: str = Field(default="", pattern=r"^(logo|material:\d{1,9})?$")
    start: Seconds = 0
    frame: Literal[*FRAMES] = "none"
    effect: Literal[*EFFECTS] = "none"
    volume: float = Field(default=0, ge=0, le=2)
    text: Text = ""
    look: Literal[*LOOKS] = "outline"
    size: float = Field(default=0.064, ge=0.02, le=0.3)
    color: Literal[*TEXT_COLORS] = "white"

    @model_validator(mode="after")
    def _complete(self):
        if self.kind != "text" and not self.source:
            raise ValueError("Warstwa nie ma pliku.")
        return self


class Captions(_Part):
    on: bool = True
    style: Literal[*montage.CAPTION_STYLES] = montage.DEFAULT_CAPTION_STYLE


class Music(_Part):
    source: str = Field(default="", pattern=r"^(music|material:\d{1,9})?$")
    volume: Share = montage.MUSIC_VOLUME


class Edit(_Part):
    clips: list[Clip] = Field(min_length=1, max_length=80)
    voice: list[Speech] = Field(default_factory=list, max_length=120)
    layers: list[Layer] = Field(default_factory=list, max_length=40)
    captions: Captions = Captions()
    voice_volume: float = Field(default=1, ge=0, le=2)
    music: Music = Music()

    @property
    def total(self) -> float:
        """Rolka trwa do końca ostatniego ujęcia albo ostatniego słowa lektora."""
        spoken = [part.at + part.end - part.start for part in self.voice]
        return round(max([sum(clip.length for clip in self.clips), *spoken]), 3)

    @model_validator(mode="after")
    def _fits(self):
        if self.total > MAX_SECONDS:
            raise ValueError("Rolka może mieć najwyżej 30 minut.")
        return self


@dataclass
class Reel:
    """Wszystko, z czego powstaje rolka jednego projektu."""

    session: Session
    data_dir: Path
    brand: Brand
    item: ProductionItem
    video: ProductionVideo
    base: Path
    size: tuple[int, int]
    words: list[dict]  # czasy słów w nagraniu lektora

    def __post_init__(self):
        self.kit = branding.kit_of(self.session, self.brand.id)
        self.tuning = branding.tuning_of(self.kit)
        self.font = branding.font_path(self.data_dir, self.kit, "heading")
        self.accent = self.brand.colors.get("accent", "")
        self.primary = self.brand.colors.get("primary", "")

    @property
    def logo(self) -> Path | None:
        return (branding.logo_path(self.data_dir, self.brand.id, "dark")
                or branding.logo_path(self.data_dir, self.brand.id, "main"))

    def asset(self, source: str) -> MediaAsset:
        asset = self.session.get(MediaAsset, int(source.split(":")[1]))
        if asset is None or asset.brand_id != self.brand.id:
            raise EditError("Montaż używa materiału, którego nie ma już w bibliotece. Zamień go albo usuń z osi czasu.")
        return asset

    def file(self, source: str) -> tuple[Path, str]:
        """Plik i rodzaj źródła: scene:0, material:12, logo, voice albo music."""
        if source.startswith("scene:"):
            index, scenes = int(source.split(":")[1]), self.video.plan.get("scenes", [])
            name = scenes[index].get("clip_file", "") if index < len(scenes) else ""
            if not name:
                raise EditError(f"Scena {index + 1} nie ma jeszcze ujęcia.")
            if name.startswith("material:"):
                return self.file(name)
            path, kind = self.base / name, "video"
        elif source.startswith("material:"):
            asset = self.asset(source)
            path, kind = media.path_of(self.data_dir, asset), asset.kind
        elif source == "logo":
            path, kind = self.logo, "image"
        else:
            name = {"voice": self.video.voice_file, "music": self.video.music_file}[source]
            path, kind = self.base / name if name else None, "audio"
        if path is None or not path.is_file():
            raise EditError("Brakuje pliku, którego używa montaż. Zamień go albo usuń z osi czasu.")
        return path.resolve(), kind


def saved(video: ProductionVideo) -> Edit | None:
    """Montaż poprawiony przez człowieka."""
    data = video.plan.get("edit")
    return Edit.model_validate(data) if data else None


# --- rolka Załogi --------------------------------------------------------------------------------------------


def crew(reel: Reel, titles: list[str]) -> Edit:
    """Montaż ułożony z planu wideo: ujęcie, zdanie lektora i tekst na ekranie każdej sceny, na wierzchu logo."""
    scenes = reel.video.plan["scenes"]
    speaking = any(scene["voice"] for scene in scenes)
    clips, voice, layers, position, taken = [], [], [], 0.0, 0
    for index, (scene, title) in enumerate(zip(scenes, titles, strict=True)):
        name, length = f"scena-{index + 1}", recordings.length(scene)
        recorded, chosen = recordings.speaks(scene), scene.get("recording") or {}
        clips.append(Clip(id=name, source=f"scene:{index}", start=chosen.get("start", 0), length=max(length, MIN_LENGTH),
                          motion="punch" if reel.tuning.punch_cuts and speaking and not recorded else "none",
                          volume=1 if recorded else 0))
        spoken = reel.words[taken:taken + len(scene["voice"].split())]
        taken += len(spoken)
        if spoken and not recorded:
            start = spoken[0]["start"]
            end = reel.words[taken]["start"] if taken < len(reel.words) else spoken[-1]["end"] + END_PAUSE
            voice.append(Speech(id=f"lektor-{index + 1}", clip=name, at=round(position, 3), start=start,
                                end=max(min(end, start + length), start + 0.05)))
        if title and reel.tuning.screen_text:
            layers.append(_title(reel, name, title, index == 0, position, length))
        position += length
    if reel.logo:
        layers.append(_logo(reel))
    return Edit(clips=clips, voice=voice, layers=layers,
                captions=Captions(style=reel.kit.caption_style if reel.kit.caption_style in montage.CAPTION_STYLES
                                  else montage.DEFAULT_CAPTION_STYLE),
                music=Music(source="music" if reel.video.music_file else ""))


def _title(reel: Reel, clip: str, text: str, hook: bool, at: float, length: float) -> Layer:
    """Tekst sceny u góry kadru; hak w pierwszej scenie jest większy, z podkreśleniem w kolorze marki."""
    width, height = reel.size
    layer = Layer(id=f"tekst-{clip}", kind="text", clip=clip, at=round(at, 3), length=max(length, MIN_LENGTH),
                  x=montage.TEXT_CENTER, width=montage.TEXT_AREA, look="hook" if hook else "outline",
                  size=montage.TITLE_SIZE * (1.25 if hook else 1),
                  text=text.upper() if uppercase(reel.tuning.headline_case, False) else text)
    top = 0.15 if height > width else 0.07
    layer.y = round(top + picture(reel, layer).height / 2 / height, 4)
    return layer


def _logo(reel: Reel) -> Layer:
    width, height = reel.size
    layer = Layer(id="logo", kind="image", source="logo", x=0.16, width=0.2)
    layer.y = round((width * 0.06 + picture(reel, layer).height / 2) / height, 4)
    return layer


# --- obrazy wspólne dla podglądu i eksportu ------------------------------------------------------------------


def picture(reel: Reel, layer: Layer) -> Image.Image:
    """Gotowy obraz warstwy w skali rolki: tekst, zdjęcie z ramką i efektem albo sama ramka filmu."""
    width = max(2, round(reel.size[0] * layer.width))
    if layer.kind == "text":
        color = {"white": "#FFFFFF", "ink": "#1B1B18", "accent": reel.accent, "primary": reel.primary}[layer.color]
        return montage.text_image(layer.text, reel.size[0], reel.font, layer.look, layer.size, color, reel.accent,
                                  reel.primary, layer.width)
    path, _ = reel.file(layer.source)
    if layer.kind == "video":
        size = _film_size(path, width, layer)
        return montage.shape(size, FRAMES[layer.frame], reel.accent)[1]
    with Image.open(path) as source:
        return montage.framed(source, width, FRAMES[layer.frame], layer.effect, reel.accent)


def _film_size(path: Path, width: int, layer: Layer) -> tuple[int, int]:
    with Image.open(thumbnail(path)) as still:
        ratio = still.height / still.width
    width = max(2, round(width / 2) * 2)
    return width, width if FRAMES[layer.frame].square else max(2, round(width * ratio / 2) * 2)


def caption(reel: Reel, text: str, active: int | None, style: str) -> Image.Image:
    return montage.caption_image(text.split(), reel.size[0], reel.font, montage.caption_style(style, reel.tuning), active,
                                 reel.accent, reel.primary)


def thumbnail(path: Path) -> Path:
    """Klatka z początku filmu: miniatura na osi czasu i proporcje obrazu po obrocie."""
    target = path.parent / PREVIEWS / f"{path.stem}.jpg"
    if not target.is_file():
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(montage.frames(path, [0.0], 360)[0])
    return target


def playable(path: Path) -> Path | None:
    """Plik, który odtworzy przeglądarka: oryginał albo jego lekka kopia. None: kopia jeszcze nie powstała."""
    info = montage.describe(path)
    size = re.search(r"Video:.*?(\d{3,5})x(\d{3,5})", info)
    simple = re.search(r"Video: (h264|vp8|vp9|av1)\b.*yuv420p[,(]", info) and path.suffix.lower() in {".mp4", ".m4v", ".webm"}
    if simple and size and max(map(int, size.groups())) <= 1920 and path.stat().st_size < 150 * 1024**2:
        return path
    copy = path.parent / PREVIEWS / f"{path.stem}.mp4"
    return copy if copy.is_file() else None


def make_playable(context: JobContext, path: Path) -> None:
    """Lekka kopia do podglądu, w tle. Drugie pytanie o to samo nagranie nie zaczyna pracy od nowa."""
    target = path.parent / PREVIEWS / f"{path.stem}.mp4"
    if target in _copying or target.is_file():
        return
    _copying.add(target)
    try:
        montage.browser_copy(path, target)
    except montage.MontageError as error:
        diagnostics.save(context.log_dir, "podglad", error.diagnostics)
    finally:
        _copying.discard(target)


def source_info(reel: Reel, source: str) -> dict:
    """Co edytor musi wiedzieć o źródle: rodzaj, długość, dźwięk, wyrównanie głośności i gotowość podglądu."""
    path, kind = reel.file(source)
    info = {"source": source, "kind": kind, "duration": None, "sound": False, "gain": 1.0, "ready": True, "ratio": None}
    if kind == "image":
        with Image.open(path) as image:
            info["ratio"] = image.width / image.height
        return info
    if kind not in {"video", "audio"}:
        raise EditError("Na oś czasu dodasz zdjęcie, film albo dźwięk.")
    info["duration"], info["sound"] = montage.probe(path)
    if kind == "video":
        with Image.open(thumbnail(path)) as image:
            info["ratio"] = image.width / image.height
        info["ready"] = playable(path) is not None
        if info["sound"]:
            info["gain"] = _gain(reel, path)
    return info


def _gain(reel: Reel, path: Path) -> float:
    """O ile zmienić głośność nagrania, żeby brzmiało tak głośno jak lektor."""
    level = montage.loudness(path)
    if level is None:
        return 1.0
    narrator = montage.loudness(reel.file("voice")[0]) if reel.video.voice_file else None
    return round(min(max(10 ** (((VOICE_LEVEL if narrator is None else narrator) - level) / 20), 0.1), 8), 4)


def sources(edit: Edit) -> set[str]:
    used = {clip.source for clip in edit.clips} | {layer.source for layer in edit.layers if layer.source}
    return used | ({edit.music.source} if edit.music.source else set())


def presets() -> dict:
    """Zestawy i liczby, według których podgląd rysuje to samo co montaż."""
    def options(catalog: dict) -> list[dict]:
        return [{"key": key, "name": getattr(value, "label", value)} for key, value in catalog.items()]

    return {"effects": [{"key": key, "name": effect.label, "matrix": effect.matrix} for key, effect in EFFECTS.items()],
            "frames": [{"key": key, "name": frame.label, "border": frame.border, "radius": frame.radius, "square": frame.square}
                       for key, frame in FRAMES.items()],
            "motions": options(MOTIONS), "transitions": options(TRANSITIONS), "entrances": options(ENTRANCES),
            "looks": options(LOOKS), "colors": options(TEXT_COLORS), "caption_styles": options(montage.CAPTION_STYLES),
            "timing": {"transition": TRANSITION_SECONDS, "entrance": ENTRANCE_SECONDS, "slide": SLIDE, "drift": DRIFT,
                       "cut_after": CUT_AFTER, "cut_every": CUT_EVERY, "punch_in": PUNCH_IN, "fps": montage.FPS}}


# --- montaż --------------------------------------------------------------------------------------------------


def spoken_words(edit: Edit, words: list[dict]) -> list[dict]:
    """Słowa napisów w czasie rolki. Poprawiony tekst o tej samej liczbie słów zostaje w rytmie lektora,
    a inny rozkłada się równo w czasie fragmentu."""
    result = []
    for part in sorted(edit.voice, key=lambda speech: speech.at):
        heard = [word for word in words if part.start - 0.01 <= word["start"] < part.end - 0.01]
        texts = part.text.split()
        if texts and len(texts) == len(heard):
            heard = [{**word, "text": text} for word, text in zip(heard, texts, strict=True)]
        elif texts:
            first, last = (heard[0]["start"], heard[-1]["end"]) if heard else (part.start, part.end)
            step = (last - first) / len(texts)
            heard = [{"text": text, "start": first + step * n, "end": first + step * (n + 1)} for n, text in enumerate(texts)]
        shift = part.at - part.start
        result += [{"text": word["text"], "start": round(word["start"] + shift, 3),
                    "end": round(min(word["end"], part.end) + shift, 3)} for word in heard]
    return result


def captions_of(reel: Reel, edit: Edit) -> list[montage.Caption]:
    if not edit.captions.on:
        return []
    return montage.chunk_words(spoken_words(edit, reel.words), montage.caption_style(edit.captions.style, reel.tuning))


def render(reel: Reel, edit: Edit, workdir: Path, out: Path) -> float:
    """Montuje rolkę do pliku i zwraca jej długość."""
    total = edit.total
    shots, sounds, position = [], [], 0.0
    for clip in edit.clips:
        path, kind = reel.file(clip.source)
        shots.append(montage.Shot(path, kind == "image", clip.length, clip.start, clip.zoom, clip.x, clip.y, clip.effect,
                                  clip.motion, clip.transition))
        sounds += _recorded(reel, path, kind, clip.start, clip.length, position, clip.volume)
        position += clip.length
    if edit.voice:
        voice, _ = reel.file("voice")
        sounds += [montage.Sound(voice, part.start, part.end - part.start, part.at, edit.voice_volume) for part in edit.voice]
    overlays = []
    for number, layer in enumerate(edit.layers):
        length = min(layer.length or total, total - layer.at)
        if length <= 0:
            continue
        path = workdir / f"warstwa-{number}.png"
        image = picture(reel, layer)
        image.save(path, compress_level=1)
        left = round(layer.x * reel.size[0] - image.width / 2)
        top = round(layer.y * reel.size[1] - image.height / 2)
        still = montage.Overlay(path.resolve(), layer.at, length, left, top, layer.opacity, layer.enter)
        if layer.kind == "video":
            film, kind = reel.file(layer.source)
            mask = workdir / f"maska-{number}.png"
            montage.shape(image.size, FRAMES[layer.frame], reel.accent)[0].save(mask)
            overlays.append(montage.Overlay(film, layer.at, length, left, top, layer.opacity, layer.enter, image.size,
                                            layer.start, layer.effect, mask.resolve() if FRAMES[layer.frame].radius else None))
            sounds += _recorded(reel, film, kind, layer.start, length, layer.at, layer.volume)
            if not FRAMES[layer.frame].border:
                continue
        overlays.append(still)
    music = montage.Music(reel.file(edit.music.source)[0], edit.music.volume) if edit.music.source and edit.music.volume else None
    montage.render(shots, overlays, sounds, music, captions_of(reel, edit), reel.size, total, workdir, out.resolve(), reel.font,
                   montage.caption_style(edit.captions.style, reel.tuning), reel.accent, reel.primary)
    return total


def _recorded(reel: Reel, path: Path, kind: str, start: float, length: float, at: float, volume: float) -> list[montage.Sound]:
    """Oryginalny dźwięk filmu, wyrównany do głośności lektora."""
    if kind != "video" or volume <= 0:
        return []
    duration, sound = montage.probe(path)
    if not sound or start >= duration:
        return []
    return [montage.Sound(path, start, min(length, duration - start), at, volume * _gain(reel, path))]


def png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "PNG", compress_level=1)
    return buffer.getvalue()
