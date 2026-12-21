"""Montaż rolki ffmpegiem: ujęcia przycięte do rozmiaru, napisy i logo marki, lektor z muzyką, równa głośność.

ffmpeg pochodzi z pakietu imageio-ffmpeg, więc działa bez osobnej instalacji (także na Windows).
"""

import subprocess
from dataclasses import dataclass
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
FPS = 30
MUSIC_VOLUME = 0.12  # muzyka pod lektorem: wyraźnie ciszej niż głos
TARGET_LOUDNESS = -14  # LUFS, poziom zalecany przez serwisy wideo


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


@dataclass(frozen=True)
class Caption:
    text: str
    start: float
    end: float


def ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _font(path: Path | None, size: int) -> ImageFont.FreeTypeFont:
    if path and path.is_file():
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            pass
    return ImageFont.truetype(str(FONTS / "DMSans-Bold.ttf"), size)


def caption_image(text: str, width: int, font_path: Path | None, out: Path) -> None:
    """Napis: biały tekst z ciemnym obrysem, czytelny na każdym tle; najwyżej dwie linie."""
    size = round(width * 0.062)
    font = _font(font_path, size)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    max_width = round(width * 0.86)
    words, lines, line = text.split(), [], ""
    for word in words:
        candidate = f"{line} {word}".strip()
        if probe.textlength(candidate, font=font) <= max_width or not line:
            line = candidate
        else:
            lines.append(line)
            line = word
    lines.append(line)
    stroke = max(4, size // 10)
    line_height = round(size * 1.25)
    image = Image.new("RGBA", (width, line_height * len(lines[:2]) + stroke * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for index, part in enumerate(lines[:2]):
        draw.text((width / 2, stroke + index * line_height), part, font=font, fill=(255, 255, 255, 255),
                  stroke_width=stroke, stroke_fill=(10, 12, 16, 255), anchor="ma")
    image.save(out)


def assemble(shots: list[Shot], size: tuple[int, int], voice: Path, music: Path | None, captions: list[Caption],
             caption_font: Path | None, logo: Path | None, workdir: Path, out: Path) -> float:
    """Składa MP4 i zwraca jego długość w sekundach."""
    width, height = size
    total = round(sum(shot.duration for shot in shots), 3)
    inputs: list[str] = []
    filters: list[str] = []
    for index, shot in enumerate(shots):
        if shot.still:
            inputs += ["-loop", "1", "-t", f"{shot.duration:.3f}", "-i", str(shot.path)]
        else:
            inputs += ["-i", str(shot.path)]
        filters.append(
            f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
            f"fps={FPS},setsar=1,tpad=stop_mode=clone:stop_duration={shot.duration:.3f},"
            f"trim=duration={shot.duration:.3f},setpts=PTS-STARTPTS[v{index}]")
    filters.append("".join(f"[v{i}]" for i in range(len(shots))) + f"concat=n={len(shots)}:v=1:a=0[base]")

    stream, position = "base", len(shots)
    caption_y = round(height * (0.62 if height > width else 0.78))
    for number, caption in enumerate(captions):
        png = workdir / f"napis-{number}.png"
        caption_image(caption.text, width, caption_font, png)
        inputs += ["-i", str(png)]
        filters.append(f"[{stream}][{position}:v]overlay=x=0:y={caption_y}:"
                       f"enable='between(t,{caption.start:.3f},{caption.end:.3f})'[c{number}]")
        stream, position = f"c{number}", position + 1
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
