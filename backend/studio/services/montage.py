"""Montaż rolki ffmpegiem: ujęcia z przejściami, warstwy, napisy, lektor z nagraniami i muzyką, równa głośność.

ffmpeg pochodzi z pakietu imageio-ffmpeg, więc działa bez osobnej instalacji (także na Windows).
"""

import re
import subprocess
from dataclasses import dataclass, field, replace
from functools import lru_cache
from itertools import zip_longest
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from studio.catalog import editing
from studio.catalog.design import Tuning, uppercase
from studio.catalog.fonts import FOLDER as FONT_FOLDER

FPS = 30
MUSIC_VOLUME = 0.12  # muzyka pod lektorem: wyraźnie ciszej niż głos
TARGET_LOUDNESS = -14  # LUFS, poziom zalecany przez serwisy wideo
DEFAULT_ACCENT = (255, 214, 10, 255)
TITLE_SIZE = 0.064  # tekst na ekranie sceny względem szerokości kadru
CAPTION_HOLD = 0.8  # napis zostaje na ekranie tyle po ostatnim słowie, jeśli lektor milknie
WHITE, DARK = (255, 255, 255, 255), (10, 12, 16, 255)
BT709 = "colorspace=bt709:color_primaries=bt709:color_trc=bt709"
TO_BT709 = "out_color_matrix=bt709:out_range=tv"


class MontageError(Exception):
    """Montaż się nie udał; komunikat jest dla użytkownika, szczegóły w diagnostyce."""

    def __init__(self, message: str, diagnostics: str = ""):
        super().__init__(message)
        self.diagnostics = diagnostics


@dataclass(frozen=True)
class Shot:
    """Ujęcie na głównej ścieżce: fragment filmu albo zdjęcie, wykadrowane do rozmiaru rolki."""

    path: Path
    still: bool  # zdjęcie albo grafika: obraz stoi przez cały czas ujęcia
    duration: float
    start: float = 0.0  # od której sekundy pliku
    zoom: float = 1.0
    x: float = 0.5  # która część za dużego obrazu zostaje: 0 lewa lub górna, 1 prawa lub dolna
    y: float = 0.5
    effect: str = "none"
    motion: str = "none"
    transition: str = "cut"  # wejście tego ujęcia


@dataclass(frozen=True)
class Overlay:
    """Warstwa nad ujęciami: gotowy obraz PNG albo film (size: rozmiar, mask: kształt)."""

    path: Path
    at: float
    duration: float
    left: int
    top: int
    opacity: float = 1.0
    enter: str = "none"
    size: tuple[int, int] | None = None
    start: float = 0.0
    effect: str = "none"
    mask: Path | None = None


@dataclass(frozen=True)
class Sound:
    """Fragment dźwięku w miejscu rolki: lektor albo nagranie."""

    path: Path
    start: float
    duration: float
    at: float
    volume: float = 1.0


@dataclass(frozen=True)
class Music:
    path: Path
    volume: float = MUSIC_VOLUME


@dataclass(frozen=True)
class Caption:
    text: str
    start: float
    end: float
    word_starts: tuple[float, ...] = ()  # początek każdego słowa z text.split(); puste: napis bez podświetlania


def ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _font(path: Path | None, size: int) -> ImageFont.FreeTypeFont:
    if path and path.is_file():
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            pass
    return ImageFont.truetype(str(FONT_FOLDER / "DMSans-Bold.ttf"), size)


@dataclass(frozen=True)
class CaptionStyle:
    """Styl napisów marki: ile słów naraz, wielkość liter i sposób wyróżnienia słowa, które właśnie pada."""

    label: str
    description: str
    words: int  # najwięcej słów na ekranie
    chars: int  # najwięcej znaków na ekranie
    size: float  # wysokość liter względem szerokości kadru
    uppercase: bool = False
    pop: float = 1.0  # powiększenie wypowiadanego słowa
    highlight: bool = True  # wypowiadane słowo w kolorze akcentu; bez tego pozostałe słowa są przygaszone
    panel: bool = False  # tekst na tle w kolorze marki


CAPTION_STYLES = {
    "highlight": CaptionStyle("Wyróżnienie", "Do 3 słów, wypowiadane słowo w kolorze akcentu. Edukacja i biznes.",
                              3, 20, 0.068),
    "dynamic": CaptionStyle("Dynamiczny", "1–2 słowa WERSALIKAMI, wypowiadane słowo większe i w kolorze akcentu. "
                            "Energia, opinie, motywacja.", 2, 16, 0.078, uppercase=True, pop=1.14),
    "calm": CaptionStyle("Spokojny", "Do 5 słów, zwykła pisownia, bez koloru: pozostałe słowa przygaszone. "
                         "Lifestyle, wellness, poradniki.", 5, 30, 0.058, highlight=False),
    "panel": CaptionStyle("Panel", "Do 4 słów na tle w kolorze marki, wypowiadane słowo w kolorze akcentu. "
                          "Spójny wygląd jak w siatce profilu.", 4, 26, 0.062, panel=True),
}
DEFAULT_CAPTION_STYLE = "highlight"


def caption_style(key: str, tuning: Tuning) -> CaptionStyle:
    """Styl napisów marki z jej dostrojeniem (wielkość, wersaliki)."""
    style = CAPTION_STYLES.get(key, CAPTION_STYLES[DEFAULT_CAPTION_STYLE])
    return replace(style, size=style.size * tuning.caption_scale,
                   uppercase=uppercase(tuning.caption_case, style.uppercase))
TEXT_AREA = 0.74  # szerokość napisów względem kadru: zapas na przyciski serwisu po prawej
TEXT_CENTER = 0.47  # środek napisów lekko w lewo, z dala od przycisków polubień i komentarzy


def _rgb(color: str, fallback: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    value = color.lstrip("#")
    try:
        return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16), 255) if len(value) == 6 else fallback
    except ValueError:
        return fallback


def caption_image(words: list[str], width: int, font_path: Path | None, style: CaptionStyle,
                  active: int | None = None, accent: str = "", panel: str = "") -> Image.Image:
    """Napis: słowa z ciemnym obrysem (albo na tle w kolorze marki); słowo active wyróżnione według stylu.
    Płótno ma zawsze ten sam rozmiar (dwie linie), żeby klatki napisów składały się w jedną ścieżkę."""
    size = round(width * style.size)
    font, big = _font(font_path, size), _font(font_path, round(size * style.pop))
    words = [word.upper() for word in words] if style.uppercase else words
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    space = probe.textlength(" ", font=font)

    def length(index: int) -> float:
        return probe.textlength(words[index], font=big if index == active else font)

    lines: list[list[int]] = [[]]
    for index in range(len(words)):
        if lines[-1] and sum(length(i) for i in [*lines[-1], index]) + space * len(lines[-1]) > width * TEXT_AREA:
            lines.append([])
        lines[-1].append(index)
    stroke = 0 if style.panel else max(4, size // 10)
    pad = round(size * 0.35) if style.panel else 0
    line_height = round(size * style.pop * 1.22)
    ascent = big.getmetrics()[0]
    image = Image.new("RGBA", (width, line_height * 2 + (stroke + pad) * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    rows = [line for line in lines[:2] if line]
    widths = [sum(length(i) for i in line) + space * (len(line) - 1) for line in rows]
    if style.panel and rows:
        half = max(widths) / 2 + pad
        draw.rounded_rectangle((width * TEXT_CENTER - half, 0, width * TEXT_CENTER + half,
                                line_height * len(rows) + pad * 2), radius=pad,
                               fill=_rgb(panel, (20, 20, 24, 255))[:3] + (235,))
    accent_color = _rgb(accent, DEFAULT_ACCENT)
    for row, (line, line_width) in enumerate(zip(rows, widths, strict=True)):
        x = width * TEXT_CENTER - line_width / 2
        baseline = stroke + pad + row * line_height + ascent
        for i in line:
            dimmed = not style.highlight and active is not None and i != active
            fill = accent_color if style.highlight and i == active else (255, 255, 255, 140 if dimmed else 255)
            draw.text((x, baseline), words[i], font=big if i == active else font, anchor="ls", fill=fill,
                      stroke_width=stroke, stroke_fill=(10, 12, 16, 140 if dimmed else 255))
            x += length(i) + space
    return image


def chunk_words(words: list[dict], style: CaptionStyle) -> list[Caption]:
    """Napisy z czasów słów lektora: po kilka słów według stylu, koniec zdania zamyka napis."""
    captions, chunk = [], []
    for word in words:
        chunk.append(word)
        text = " ".join(w["text"] for w in chunk)
        if len(chunk) >= style.words or len(text) >= style.chars or word["text"][-1] in ".!?":
            captions.append(chunk)
            chunk = []
    if chunk:
        captions.append(chunk)
    return [Caption(" ".join(w["text"] for w in group), group[0]["start"],
                    min(following[0]["start"], group[-1]["end"] + CAPTION_HOLD) if following  # bez mrugania między napisami
                    else group[-1]["end"],
                    tuple(w["start"] for w in group))
            for group, following in zip_longest(captions, captions[1:])]


def caption_frames(captions: list[Caption]) -> list[tuple[float, float, str, int | None]]:
    """Kolejne stany napisów: od, do, tekst i numer wypowiadanego słowa (None: napis bez podświetlania)."""
    frames, position = [], 0.0
    for caption in captions:
        timed = len(caption.word_starts) == len(caption.text.split())
        starts = caption.word_starts if timed else (caption.start,)
        for index, start in enumerate(starts):
            end = starts[index + 1] if index + 1 < len(starts) else caption.end
            if end > max(start, position):
                frames.append((max(start, position), end, caption.text, index if timed else None))
                position = end
    return frames


def _caption_track(captions: list[Caption], width: int, font_path: Path | None, style: CaptionStyle, accent: str,
                   panel: str, total: float, workdir: Path) -> Path:
    """Napisy jako jedna ścieżka obrazów (concat ffmpeg): każde słowo wyróżnia się, gdy lektor je mówi.
    Jedno wejście zamiast nakładki na każdy napis: długa rolka nie rozdmuchuje polecenia ffmpeg."""
    blank = workdir / "napis-pusty.png"
    caption_image([], width, font_path, style).save(blank)
    segments: list[tuple[Path, float]] = []
    position = 0.0
    for number, (start, end, text, active) in enumerate(caption_frames(captions)):
        if start > position:
            segments.append((blank, start - position))
        png = workdir / f"napis-{number}.png"
        caption_image(text.split(), width, font_path, style, active, accent, panel).save(png)
        segments.append((png, end - start))
        position = end
    if position < total:
        segments.append((blank, total - position))
    return _concat_list(segments, blank, workdir / "napisy.txt")


def cut_points(duration: float) -> list[tuple[float, float, float]]:
    """Cięcia z przybliżeniem w dłuższym ujęciu: (początek, koniec, przybliżenie). Krótkie zostaje w całości;
    dłuższe co ok. 1,8 s przeskakuje między pełnym kadrem a przybliżonym, jak w montażu rolek."""
    if duration < editing.CUT_AFTER:
        return [(0.0, duration, 1.0)]
    parts = max(2, int(duration / editing.CUT_EVERY + 0.5))
    step = duration / parts
    return [(round(i * step, 3), round(duration if i == parts - 1 else (i + 1) * step, 3),
             editing.PUNCH_IN if i % 2 else 1.0) for i in range(parts)]


def text_image(text: str, width: int, font_path: Path | None, look: str, size: float, color: str, accent: str,
               panel: str, area: float = TEXT_AREA) -> Image.Image:
    """Tekst na ekranie, przycięty do swojego rozmiaru. size i area względem szerokości kadru, color: #RRGGBB."""
    height = round(width * size)
    font = _font(font_path, height)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        lines.append("")
        for word in paragraph.split():
            candidate = f"{lines[-1]} {word}".strip()
            if lines[-1] and probe.textlength(candidate, font=font) > width * area:
                lines.append(word)
            else:
                lines[-1] = candidate
    stroke = max(4, height // 9) if look in {"outline", "hook"} else 0
    pad = round(height * 0.4) if look == "panel" else stroke
    line_height = round(height * 1.2)
    bar = max(6, height // 9) if look == "hook" else 0
    fill = _rgb(color, WHITE)
    widest = max(probe.textlength(line, font=font) for line in lines)
    image = Image.new("RGBA", (max(round(widest) + pad * 2, 2), line_height * len(lines) + pad * 2 + bar * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    if look == "panel":
        draw.rounded_rectangle((0, 0, image.width - 1, image.height - 1), radius=pad, fill=_rgb(panel, (20, 20, 24, 255)))
    edge = DARK if sum(fill[:3]) > 300 else WHITE
    for row, line in enumerate(lines):
        draw.text((image.width / 2, pad + row * line_height), line, font=font, anchor="ma", fill=fill,
                  stroke_width=stroke, stroke_fill=edge)
    if bar:
        half = min(width * 0.06, image.width / 2)
        draw.rectangle((image.width / 2 - half, image.height - bar, image.width / 2 + half, image.height),
                       fill=_rgb(accent, DEFAULT_ACCENT))
    return image


def shape(size: tuple[int, int], frame: editing.Frame, accent: str) -> tuple[Image.Image, Image.Image]:
    """Kształt warstwy (maska) i sama ramka z pustym środkiem."""
    scale = 4  # wygładzone krawędzie
    width, height = size
    big = (width * scale, height * scale)
    radius, border = frame.radius * big[0], frame.border * big[0]
    outer, inner = Image.new("L", big, 0), Image.new("L", big, 0)
    ImageDraw.Draw(outer).rounded_rectangle((0, 0, big[0] - 1, big[1] - 1), radius=radius, fill=255)
    ImageDraw.Draw(inner).rounded_rectangle((border, border, big[0] - 1 - border, big[1] - 1 - border),
                                            radius=max(radius - border, 0), fill=255)
    outer, inner = outer.resize(size, Image.Resampling.LANCZOS), inner.resize(size, Image.Resampling.LANCZOS)
    ring = Image.new("RGBA", size, WHITE if frame.color == "white" else _rgb(accent, DEFAULT_ACCENT))
    ring.putalpha(ImageChops.subtract(outer, inner) if border else Image.new("L", size, 0))
    return outer, ring


def framed(picture: Image.Image, width: int, frame: editing.Frame, effect: str, accent: str) -> Image.Image:
    """Zdjęcie albo grafika na warstwie: rozmiar, efekt, kształt i ramka. Przezroczystość pliku zostaje."""
    picture = ImageOps.exif_transpose(picture).convert("RGBA")
    height = width if frame.square else max(2, round(width * picture.height / picture.width))
    picture = ImageOps.fit(picture, (width, height), Image.Resampling.LANCZOS)
    alpha = picture.getchannel("A")
    if matrix := editing.EFFECTS[effect].matrix:
        scaled = tuple(value * 255 if index % 4 == 3 else value for index, value in enumerate(matrix))
        picture = picture.convert("RGB").convert("RGB", scaled).convert("RGBA")
    mask, ring = shape(picture.size, frame, accent)
    picture.putalpha(ImageChops.multiply(alpha, mask))
    picture.alpha_composite(ring)
    return picture


def _concat_list(segments: list[tuple[Path, float]], blank: Path, listing: Path) -> Path:
    """Lista obrazów z czasami dla wejścia concat ffmpeg (ostatni plik powtórzony, jak wymaga concat)."""
    lines = [f"file '{path.as_posix()}'\nduration {duration:.3f}" for path, duration in segments if duration > 0.001]
    last = segments[-1][0] if segments else blank
    listing.write_text("\n".join([*lines, f"file '{last.as_posix()}'"]) + "\n", encoding="utf-8")
    return listing


def silence(out: Path, seconds: float) -> None:
    """Ścieżka lektora dla rolki bez słów."""
    result = subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                             "-t", f"{seconds:.3f}", str(out)], capture_output=True, text=True, timeout=60, check=False)
    if result.returncode != 0:
        raise MontageError("Nie udało się przygotować rolki bez lektora.", result.stderr[-2000:])


@lru_cache(maxsize=256)
def _described(path: str, _changed: int) -> str:
    return subprocess.run([ffmpeg(), "-hide_banner", "-i", path], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60, check=False).stderr


def describe(path: Path) -> str:
    """Opis pliku z ffmpeg: długość, kodeki i kolory."""
    return _described(str(path), path.stat().st_mtime_ns)


def probe(path: Path) -> tuple[float, bool]:
    """Długość nagrania w sekundach i to, czy ma dźwięk."""
    info = describe(path)
    found = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    if not found:
        raise MontageError("Nie da się odczytać długości tego nagrania. Zapisz je jako MP4 i wgraj ponownie.", info[-2000:])
    hours, minutes, seconds = found.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds), re.search(r"Stream #.*Audio:", info) is not None


@lru_cache(maxsize=256)
def _measured(path: str, _changed: int) -> float | None:
    info = subprocess.run([ffmpeg(), "-hide_banner", "-t", "180", "-i", path, "-vn", "-af", "ebur128", "-f", "null", "-"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False).stderr
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", info)
    return float(found[-1]) if found and float(found[-1]) > -60 else None


def loudness(path: Path) -> float | None:
    """Głośność nagrania w LUFS (z pierwszych 3 minut); None, gdy to cisza."""
    return _measured(str(path), path.stat().st_mtime_ns)


def browser_copy(source: Path, out: Path) -> None:
    """Lekka kopia filmu do podglądu w edytorze. Eksport zawsze bierze oryginał."""
    part = out.with_suffix(".tmp.mp4")
    result = subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(source), "-vf",
                             "scale='if(gt(iw,ih),-2,540)':'if(gt(iw,ih),540,-2)',format=yuv420p", "-c:v", "libx264",
                             "-preset", "veryfast", "-crf", "26", "-g", "30", "-c:a", "aac", "-b:a", "128k", "-ac", "2",
                             "-movflags", "+faststart", str(part)], capture_output=True, text=True, encoding="utf-8",
                            errors="replace", check=False)
    if result.returncode != 0:
        part.unlink(missing_ok=True)
        raise MontageError("Nie udało się przygotować podglądu nagrania.", result.stderr[-4000:])
    part.replace(out)


def _graph_option() -> str:
    """Długi opis filtrów idzie z pliku, bo Windows ogranicza długość polecenia. Nazwa opcji zależy od wersji ffmpeg."""
    version = subprocess.run([ffmpeg(), "-version"], capture_output=True, text=True, timeout=30, check=False).stdout
    found = re.match(r"ffmpeg version n?(\d+)", version)
    return "-/filter_complex" if not found or int(found.group(1)) >= 7 else "-filter_complex_script"


def _color(effect: str, workdir: Path) -> str:
    """Efekt koloru jako tablica LUT z tej samej macierzy, której używa podgląd."""
    matrix = editing.EFFECTS[effect].matrix
    if not matrix:
        return ""
    name, steps = f"efekt-{effect}.cube", 17
    if not (workdir / name).is_file():
        rows = [f"LUT_3D_SIZE {steps}"]
        for blue in range(steps):
            for green in range(steps):
                for red in range(steps):
                    color = (red / (steps - 1), green / (steps - 1), blue / (steps - 1), 1.0)
                    rows.append(" ".join(f"{min(max(sum(m * c for m, c in zip(matrix[i:i + 4], color, strict=True)), 0), 1):.5f}"
                                         for i in (0, 4, 8)))
        (workdir / name).write_text("\n".join(rows) + "\n", encoding="ascii")
    return f",scale=in_color_matrix=bt709,format=gbrp,lut3d=file={name},scale={TO_BT709},format=yuv420p"


def _movement(motion: str, frames: int, duration: float) -> str:
    """Ruch kadru przez przekształcenie obrazu z dokładnością do ułamka piksela, więc bez drgania."""
    if motion == "none":
        return ""
    if motion == "punch":
        close = [f"between(on,{round(start * FPS)},{round(end * FPS) - 1})"
                 for start, end, zoom in cut_points(duration) if zoom > 1]
        if not close:
            return ""
        zoom = f"(1+{editing.PUNCH_IN - 1:.2f}*({'+'.join(close)}))"
    else:
        share = f"min(on/{max(frames - 1, 1)},1)"
        zoom = f"(1+{editing.DRIFT}*{share if motion == 'in' else f'(1-{share})'})"
    low, high = f"(1-1/{zoom})/2", f"(1+1/{zoom})/2"
    return (f",perspective=x0='W*{low}':y0='H*{low}':x1='W*{high}':y1='H*{low}':x2='W*{low}':y2='H*{high}'"
            f":x3='W*{high}':y3='H*{high}':interpolation=cubic:eval=frame")


def _source(path: Path, still: bool, start: float, seconds: float) -> tuple[list[str], str]:
    """Wejście obrazu i początek jego filtrów. Film bez opisu kolorów czytamy jak przeglądarka: HD to BT.709."""
    if still:
        return ["-loop", "1", "-framerate", str(FPS), "-t", f"{seconds:.3f}", "-i", str(path)], ""
    inputs = [*(["-ss", f"{start:.3f}"] if start else []), "-t", f"{seconds:.3f}", "-i", str(path)]
    untagged = not re.search(r"Video:.*(bt709|bt470|smpte170m|bt2020)", describe(path))
    return inputs, f"setparams={BT709}," if untagged else ""


@dataclass
class _Graph:
    inputs: list[str] = field(default_factory=list)
    filters: list[str] = field(default_factory=list)
    count: int = 0

    def add(self, *arguments: str) -> int:
        self.inputs += arguments
        self.count += 1
        return self.count - 1


def _picture(graph: _Graph, shots: list[Shot], size: tuple[int, int], total: float, workdir: Path) -> str:
    """Główna ścieżka: ujęcia jedno po drugim. Przejście nakłada początek ujęcia na dalszy ciąg poprzedniego,
    więc nie skraca rolki. Długości liczymy w klatkach, żeby obraz nie rozjechał się z dźwiękiem."""
    width, height = size
    bounds, position = [0], 0.0
    for shot in shots:
        position += shot.duration
        bounds.append(round(position * FPS))
    bounds[-1] = max(bounds[-1], round(total * FPS))
    overlap = [0 if shot.transition == "cut" or index == 0
               else min(round(editing.TRANSITION_SECONDS * FPS), (bounds[index + 1] - bounds[index]) // 2)
               for index, shot in enumerate(shots)] + [0]
    result = ""
    for index, shot in enumerate(shots):
        frames = bounds[index + 1] - bounds[index]
        shown = frames + overlap[index + 1]
        arguments, prefix = _source(shot.path, shot.still, shot.start, shown / FPS + 0.2)
        number = graph.add(*arguments)
        big = f"{round(width * shot.zoom / 2) * 2}:{round(height * shot.zoom / 2) * 2}"
        graph.filters.append(
            f"[{number}:v]{prefix}fps={FPS},scale={big}:force_original_aspect_ratio=increase:{TO_BT709},"
            f"crop={width}:{height}:(iw-ow)*{shot.x:.4f}:(ih-oh)*{shot.y:.4f},setsar=1,format=yuv420p,"
            f"tpad=stop_mode=clone:stop_duration={shown / FPS + 0.1:.3f},trim=end_frame={shown},setpts=PTS-STARTPTS"
            f"{_movement(shot.motion, frames, frames / FPS)}{_color(shot.effect, workdir)},"
            f"setparams={BT709}:range=tv,fps={FPS},settb=1/{FPS}[v{index}]")
        if index == 0:
            result = "v0"
        elif overlap[index]:
            graph.filters.append(f"[{result}][v{index}]xfade=transition={shot.transition}:duration={overlap[index] / FPS:.4f}:"
                                 f"offset={bounds[index] / FPS:.4f},fps={FPS},settb=1/{FPS}[m{index}]")
            result = f"m{index}"
        else:
            graph.filters.append(f"[{result}][v{index}]concat=n=2:v=1:a=0,fps={FPS},settb=1/{FPS}[m{index}]")
            result = f"m{index}"
    return result


def _overlay(graph: _Graph, below: str, layer: Overlay, size: tuple[int, int], workdir: Path) -> str:
    seconds = layer.duration
    if layer.size:
        arguments, prefix = _source(layer.path, False, layer.start, seconds + 0.2)
        number = graph.add(*arguments)
        width, height = layer.size
        chain = (f"[{number}:v]{prefix}fps={FPS},scale={width}:{height}:force_original_aspect_ratio=increase:{TO_BT709},"
                 f"crop={width}:{height},setsar=1,tpad=stop_mode=clone:stop_duration={seconds:.3f},trim=duration={seconds:.3f}"
                 f"{_color(layer.effect, workdir)}")
        if layer.mask:
            mask = graph.add("-i", str(layer.mask))
            graph.filters.append(f"[{mask}:v]format=gray,loop=loop=-1:size=1,fps={FPS}[k{number}]")
            graph.filters.append(f"{chain},format=yuv420p[p{number}]")
            chain = f"[p{number}][k{number}]alphamerge=shortest=1"
        chain += ",format=yuva420p"
    else:
        number = graph.add("-i", str(layer.path))
        chain = (f"[{number}:v]format=rgba,scale={TO_BT709},format=yuva420p,loop=loop=-1:size=1,setpts=N/{FPS}/TB,fps={FPS},"
                 f"trim=duration={seconds:.3f}")
    if layer.opacity < 1:
        chain += f",colorchannelmixer=aa={layer.opacity:.3f}"
    if layer.enter != "none":
        edge = min(editing.ENTRANCE_SECONDS, seconds / 2)
        chain += (f",fade=t=in:st=0:d={edge:.3f}:alpha=1,fade=t=out:st={seconds - edge:.3f}:d={edge:.3f}:alpha=1")
    graph.filters.append(f"{chain},setparams={BT709}:range=tv,setpts=PTS-STARTPTS+{layer.at:.3f}/TB[o{number}]")
    left, top = str(layer.left), str(layer.top)
    away = f"*pow(1-clip((t-{layer.at:.3f})/{editing.ENTRANCE_SECONDS},0,1),3)"
    if layer.enter == "side":
        left += f"+{round(size[0] * editing.SLIDE)}{away}"
    if layer.enter == "up":
        top += f"+{round(size[1] * editing.SLIDE)}{away}"
    graph.filters.append(f"[{below}][o{number}]overlay=x='{left}':y='{top}':eof_action=pass[l{number}]")
    return f"l{number}"


def _audio(graph: _Graph, sounds: list[Sound], music: Music | None, total: float) -> None:
    labels = []
    for index, sound in enumerate(sounds):
        number = graph.add("-ss", f"{sound.start:.3f}", "-t", f"{sound.duration:.3f}", "-i", str(sound.path))
        graph.filters.append(f"[{number}:a:0]asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
                             f"volume={sound.volume:.4f},adelay={round(sound.at * 1000)}:all=1[a{index}]")
        labels.append(f"[a{index}]")
    if music:
        number = graph.add("-stream_loop", "-1", "-i", str(music.path))
        graph.filters.append(f"[{number}:a:0]aresample=48000,aformat=channel_layouts=stereo,volume={music.volume:.4f},"
                             f"atrim=duration={total:.3f},afade=t=out:st={max(total - 1.5, 0):.3f}:d=1.5[music]")
        labels.append("[music]")
    if not labels:
        number = graph.add("-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=48000:cl=stereo")
        graph.filters.append(f"[{number}:a]anull[aout]")
        return
    mixed = f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:normalize=0" if len(labels) > 1 else f"{labels[0]}anull"
    graph.filters.append(f"{mixed},asetpts=N/SR/TB,apad=whole_dur={total:.3f},atrim=duration={total:.3f},"
                         f"loudnorm=I={TARGET_LOUDNESS}:TP=-1.5:LRA=11[aout]")


def caption_top(size: tuple[int, int]) -> int:
    """Górna krawędź napisów: nad opisem i przyciskami serwisu."""
    return round(size[1] * (0.62 if size[1] > size[0] else 0.78))


def render(shots: list[Shot], overlays: list[Overlay], sounds: list[Sound], music: Music | None, captions: list[Caption],
           size: tuple[int, int], total: float, workdir: Path, out: Path, caption_font: Path | None = None,
           style: CaptionStyle = CAPTION_STYLES[DEFAULT_CAPTION_STYLE], accent: str = "", panel: str = "") -> None:
    """Składa MP4: ujęcia, warstwy (ostatnia na wierzchu), napisy zawsze czytelne nad nimi i dźwięk."""
    graph = _Graph()
    stream = _picture(graph, shots, size, total, workdir)
    for layer in overlays:
        stream = _overlay(graph, stream, layer, size, workdir)
    if captions:
        number = graph.add("-f", "concat", "-safe", "0", "-i", str(_caption_track(
            captions, size[0], caption_font, style, accent, panel, total, workdir)))
        graph.filters.append(f"[{number}:v]format=rgba,scale={TO_BT709},format=yuva420p,fps={FPS},"
                             f"setparams={BT709}:range=tv,setpts=PTS-STARTPTS[captions]")
        graph.filters.append(f"[{stream}][captions]overlay=x=0:y={caption_top(size)}:eof_action=pass[withcaptions]")
        stream = "withcaptions"
    _audio(graph, sounds, music, total)
    script = workdir / "filtry.txt"
    script.write_text(";\n".join(graph.filters), encoding="utf-8")
    command = [ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", *graph.inputs, _graph_option(), str(script),
               "-map", f"[{stream}]", "-map", "[aout]", "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "veryfast",
               "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS), "-colorspace", "bt709", "-color_primaries", "bt709",
               "-color_trc", "bt709", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]
    result = subprocess.run(command, cwd=workdir, capture_output=True, text=True, encoding="utf-8", errors="replace",
                            timeout=3600, check=False)
    if result.returncode != 0 or not out.is_file():
        raise MontageError("Montaż wideo się nie udał.", f"ffmpeg:\n{result.stderr[-6000:]}\n\nfiltry:\n{';'.join(graph.filters)}")


def frames(video: Path, times: list[float], width: int = 540) -> list[bytes]:
    """Klatki JPEG z gotowego wideo w podanych sekundach (do oceny wizualnej)."""
    pictures = []
    for second in times:
        result = subprocess.run([ffmpeg(), "-loglevel", "error", "-ss", f"{max(second, 0):.2f}", "-i", str(video),
                                 "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "4", "-f", "image2pipe",
                                 "-vcodec", "mjpeg", "pipe:1"], capture_output=True, check=False)
        if result.returncode != 0 or not result.stdout:
            raise MontageError("Nie udało się odczytać klatek wideo do oceny.", result.stderr.decode(errors="replace"))
        pictures.append(result.stdout)
    return pictures
