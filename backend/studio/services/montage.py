"""Montaż rolki ffmpegiem: ujęcia przycięte do rozmiaru, napisy i logo marki, lektor z muzyką, równa głośność.

ffmpeg pochodzi z pakietu imageio-ffmpeg, więc działa bez osobnej instalacji (także na Windows).
"""

import re
import subprocess
from dataclasses import dataclass, replace
from itertools import zip_longest
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

from studio.catalog.design import Tuning, uppercase
from studio.catalog.fonts import FOLDER as FONT_FOLDER

FPS = 30
MUSIC_VOLUME = 0.12  # muzyka pod lektorem: wyraźnie ciszej niż głos
TARGET_LOUDNESS = -14  # LUFS, poziom zalecany przez serwisy wideo
DEFAULT_ACCENT = (255, 214, 10, 255)
TITLE_SIZE = 0.064  # tekst na ekranie sceny względem szerokości kadru
CUT_AFTER = 2.6  # od tej długości scena dostaje cięcia z przybliżeniem
CUT_EVERY = 1.8
PUNCH_IN = 1.14  # podświetlenie słowa, gdy marka nie ma koloru akcentu


class MontageError(Exception):
    """Montaż się nie udał; komunikat jest dla użytkownika, szczegóły w diagnostyce."""

    def __init__(self, message: str, diagnostics: str = ""):
        super().__init__(message)
        self.diagnostics = diagnostics


@dataclass(frozen=True)
class Shot:
    path: Path
    still: bool  # zdjęcie albo grafika: obraz stoi przez cały czas ujęcia
    duration: float
    start: float = 0.0  # od której sekundy pliku
    steady: bool = False  # bez cięć z przybliżeniem: ktoś mówi do widza


@dataclass(frozen=True)
class Sound:
    """Kawałek ścieżki mowy: fragment pliku dopełniony ciszą do length. Bez pliku sama cisza."""

    path: Path | None
    start: float
    end: float
    length: float


@dataclass(frozen=True)
class Title:
    """Tekst na ekranie sceny; hook: pierwsza scena, większy tekst z akcentem marki."""

    text: str
    start: float
    end: float
    hook: bool = False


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
                    following[0]["start"] if following else group[-1]["end"],  # bez mrugania między napisami
                    tuple(w["start"] for w in group))
            for group, following in zip_longest(captions, captions[1:])]


def _caption_track(captions: list[Caption], width: int, font_path: Path | None, style: CaptionStyle, accent: str,
                   panel: str, total: float, workdir: Path) -> Path:
    """Napisy jako jedna ścieżka obrazów (concat ffmpeg): każde słowo wyróżnia się, gdy lektor je mówi.
    Jedno wejście zamiast nakładki na każdy napis: długa rolka nie rozdmuchuje polecenia ffmpeg."""
    blank = workdir / "napis-pusty.png"
    caption_image([], width, font_path, style).save(blank)
    segments: list[tuple[Path, float]] = []
    position = 0.0
    for number, caption in enumerate(captions):
        if caption.start > position:
            segments.append((blank, caption.start - position))
        words = caption.text.split()
        timed = len(caption.word_starts) == len(words)
        starts = caption.word_starts if timed else (caption.start,)
        for index, start in enumerate(starts):
            end = starts[index + 1] if index + 1 < len(starts) else caption.end
            png = workdir / f"napis-{number}-{index}.png"
            caption_image(words, width, font_path, style, index if timed else None, accent, panel).save(png)
            segments.append((png, end - max(start, position)))
            position = max(position, end)
    if position < total:
        segments.append((blank, total - position))
    return _concat_list(segments, blank, workdir / "napisy.txt")


def cut_points(duration: float) -> list[tuple[float, float, float]]:
    """Cięcia z przybliżeniem w dłuższej scenie: (początek, koniec, przybliżenie). Krótka scena zostaje w całości;
    dłuższa co ok. 1,8 s przeskakuje między pełnym kadrem a przybliżonym, jak w montażu rolek."""
    if duration < CUT_AFTER:
        return [(0.0, duration, 1.0)]
    parts = max(2, round(duration / CUT_EVERY))
    step = duration / parts
    return [(round(i * step, 3), round(duration if i == parts - 1 else (i + 1) * step, 3),
             PUNCH_IN if i % 2 else 1.0) for i in range(parts)]


def title_image(text: str, width: int, font_path: Path | None, hook: bool, upper: bool,
                accent: str) -> Image.Image:
    """Tekst na ekranie sceny (hasło u góry kadru); hak w pierwszej scenie jest większy, z akcentem marki."""
    size = round(width * (TITLE_SIZE * 1.25 if hook else TITLE_SIZE))
    font = _font(font_path, size)
    text = text.upper() if upper else text
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    words, lines = text.split(), [""]
    for word in words:
        candidate = f"{lines[-1]} {word}".strip()
        if lines[-1] and probe.textlength(candidate, font=font) > width * TEXT_AREA:
            lines.append(word)
        else:
            lines[-1] = candidate
    stroke, line_height = max(4, size // 9), round(size * 1.2)
    bar = max(6, size // 9) if hook else 0
    # Jedno płótno dla wszystkich scen (rozmiar haka): klatki ścieżki concat muszą mieć ten sam rozmiar.
    biggest = round(width * TITLE_SIZE * 1.25)
    image = Image.new("RGBA", (width, round(biggest * 1.2) * 2 + max(4, biggest // 9) * 2 + max(6, biggest // 9) * 3),
                      (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for row, line in enumerate(lines[:2]):
        draw.text((width * TEXT_CENTER, stroke + row * line_height), line, font=font, anchor="ma",
                  fill=(255, 255, 255, 255), stroke_width=stroke, stroke_fill=(10, 12, 16, 255))
    if hook and words:
        y = stroke * 2 + line_height * min(len(lines), 2) + bar
        draw.rectangle((width * TEXT_CENTER - width * 0.06, y, width * TEXT_CENTER + width * 0.06, y + bar),
                       fill=_rgb(accent, DEFAULT_ACCENT))
    return image


def _title_track(titles: list[Title], width: int, font_path: Path | None, upper: bool, accent: str,
                 total: float, workdir: Path) -> Path:
    blank = workdir / "haslo-puste.png"
    title_image("", width, font_path, False, upper, accent).save(blank)
    segments: list[tuple[Path, float]] = []
    position = 0.0
    for number, title in enumerate(titles):
        if title.start > position:
            segments.append((blank, title.start - position))
        png = workdir / f"haslo-{number}.png"
        title_image(title.text, width, font_path, title.hook, upper, accent).save(png)
        segments.append((png, title.end - max(title.start, position)))
        position = max(position, title.end)
    if position < total:
        segments.append((blank, total - position))
    return _concat_list(segments, blank, workdir / "hasla.txt")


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


def probe(path: Path) -> tuple[float, bool]:
    """Długość nagrania w sekundach i to, czy ma dźwięk."""
    info = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=60, check=False).stderr
    found = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    if not found:
        raise MontageError("Nie da się odczytać długości tego nagrania. Zapisz je jako MP4 i wgraj ponownie.", info[-2000:])
    hours, minutes, seconds = found.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds), re.search(r"Stream #.*Audio:", info) is not None


def soundtrack(parts: list[Sound], out: Path) -> None:
    """Jedna ścieżka mowy z lektora i własnych nagrań, z wyrównaną głośnością każdego kawałka."""
    inputs: list[str] = []
    filters: list[str] = []
    for index, part in enumerate(parts):
        if part.path and part.end > part.start:
            inputs += ["-ss", f"{part.start:.3f}", "-t", f"{part.end - part.start:.3f}", "-i", str(part.path)]
            level = f"loudnorm=I={TARGET_LOUDNESS}:TP=-1.5:LRA=11,"
        else:
            inputs += ["-f", "lavfi", "-t", "0.1", "-i", "anullsrc=r=48000:cl=mono"]
            level = ""
        filters.append(f"[{index}:a:0]{level}aresample=48000,aformat=channel_layouts=mono,apad,"
                       f"atrim=duration={part.length:.3f},asetpts=PTS-STARTPTS[a{index}]")
    filters.append("".join(f"[a{index}]" for index in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[out]")
    result = subprocess.run([ffmpeg(), "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filters),
                             "-map", "[out]", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                            timeout=600, check=False)
    if result.returncode != 0:
        raise MontageError("Nie udało się połączyć lektora z dźwiękiem nagrania.", result.stderr[-4000:])


def assemble(shots: list[Shot], size: tuple[int, int], voice: Path, music: Path | None, captions: list[Caption],
             caption_font: Path | None, logo: Path | None, workdir: Path, out: Path, accent: str = "",
             panel: str = "", style: CaptionStyle = CAPTION_STYLES[DEFAULT_CAPTION_STYLE],
             titles: list[Title] | None = None, cuts: bool = True, title_upper: bool = False) -> float:
    """Składa MP4 i zwraca jego długość w sekundach."""
    width, height = size
    total = round(sum(shot.duration for shot in shots), 3)
    inputs: list[str] = []
    filters: list[str] = []
    parts: list[str] = []
    for index, shot in enumerate(shots):
        if shot.still:
            inputs += ["-loop", "1", "-t", f"{shot.duration:.3f}", "-i", str(shot.path)]
        else:
            inputs += [*(["-ss", f"{shot.start:.3f}"] if shot.start else []), "-i", str(shot.path)]
        pieces = cut_points(shot.duration) if cuts and not shot.steady else [(0.0, shot.duration, 1.0)]
        filters.append(
            f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
            f"fps={FPS},setsar=1,tpad=stop_mode=clone:stop_duration={shot.duration:.3f},"
            f"trim=duration={shot.duration:.3f},setpts=PTS-STARTPTS"
            + (f",split={len(pieces)}" + "".join(f"[s{index}_{k}]" for k in range(len(pieces)))
               if len(pieces) > 1 else f"[s{index}_0]"))
        for k, (start, end, zoom) in enumerate(pieces):
            crop = f",scale={round(width * zoom / 2) * 2}:-2,crop={width}:{height},setsar=1" if zoom != 1.0 else ""
            filters.append(f"[s{index}_{k}]trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS{crop}"
                           f"[v{index}_{k}]")
            parts.append(f"[v{index}_{k}]")
    filters.append("".join(parts) + f"concat=n={len(parts)}:v=1:a=0[base]")

    stream, position = "base", len(shots)
    if titles:
        inputs += ["-f", "concat", "-safe", "0", "-i", str(_title_track(titles, width, caption_font, title_upper,
                                                                          accent, total, workdir))]
        filters.append(f"[{position}:v]format=rgba,fps={FPS},setpts=PTS-STARTPTS[titles]")
        title_y = round(height * (0.15 if height > width else 0.07))
        filters.append(f"[{stream}][titles]overlay=x=0:y={title_y}:eof_action=pass[withtitles]")
        stream, position = "withtitles", position + 1
    if captions:
        caption_y = round(height * (0.62 if height > width else 0.78))
        inputs += ["-f", "concat", "-safe", "0", "-i", str(_caption_track(
            captions, width, caption_font, style, accent, panel, total, workdir))]
        filters.append(f"[{position}:v]format=rgba,fps={FPS},setpts=PTS-STARTPTS[captions]")
        filters.append(f"[{stream}][captions]overlay=x=0:y={caption_y}:eof_action=pass[withcaptions]")
        stream, position = "withcaptions", position + 1
    if logo:
        inputs += ["-i", str(logo)]
        logo_width, margin = round(width * 0.2), round(width * 0.06)
        filters.append(f"[{position}:v]scale={logo_width}:-1[logo]")
        filters.append(f"[{stream}][logo]overlay=x={margin}:y={margin}[withlogo]")
        stream, position = "withlogo", position + 1

    inputs += ["-i", str(voice)]
    voice_index = position
    audio = f"[{voice_index}:a]apad,atrim=duration={total:.3f}[voice]"
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        fade_start = max(total - 1.5, 0)
        filters.append(audio)
        filters.append(f"[{voice_index + 1}:a]volume={MUSIC_VOLUME},atrim=duration={total:.3f},"
                       f"afade=t=out:st={fade_start:.3f}:d=1.5[music]")
        filters.append(f"[voice][music]amix=inputs=2:duration=first:normalize=0,"
                       f"loudnorm=I={TARGET_LOUDNESS}:TP=-1.5:LRA=11[aout]")
    else:
        filters.append(audio.replace("[voice]", f",loudnorm=I={TARGET_LOUDNESS}:TP=-1.5:LRA=11[aout]"))

    command = [ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", *inputs,
               "-filter_complex", ";".join(filters), "-map", f"[{stream}]", "-map", "[aout]",
               "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=1800, check=False)
    if result.returncode != 0 or not out.is_file():
        raise MontageError("Montaż wideo się nie udał.",
                           f"polecenie: {' '.join(command)}\n\nffmpeg:\n{result.stderr[-6000:]}")
    return total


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
