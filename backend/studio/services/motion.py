"""Animowane grafiki: tło w ruchu i warstwa z tekstem marki, która wjeżdża na nie (MP4 bez dźwięku).

Ruch tła jest darmowy (powolne przybliżenie kadru w ffmpeg) albo płatny: „żywe tło” to tło grafiki ożywione
przez Kling (image-to-video). Tekst zawsze nakłada Studio, więc litery są ostre i poprawne. Klip żywego tła
zostaje zapisany, więc zmiana tekstu albo układu nie wymaga nowego, płatnego klipu.
"""

import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

from studio.catalog.design import Tuning
from studio.services.montage import FPS, MontageError, ffmpeg

DURATION = 6.0  # animacja z ruchem kamery; żywe tło trwa tyle, ile klip
LIVE_SECONDS = 5


@dataclass(frozen=True)
class MotionStyle:
    label: str
    description: str
    zoom: float  # o ile przybliża się tło do końca animacji
    delay: float  # kiedy zaczyna wjeżdżać tekst, w sekundach
    entrance: float  # jak długo wjeżdża tekst
    slide: float  # skąd wjeżdża tekst: przesunięcie względem wysokości kadru


MOTION_STYLES = {
    "calm": MotionStyle("Spokojna", "Powolne przybliżenie tła, tekst łagodnie się pojawia.", 0.06, 0.4, 0.9, 0.025),
    "dynamic": MotionStyle("Dynamiczna", "Wyraźny ruch kamery, tekst szybko wjeżdża od dołu.", 0.14, 0.15, 0.45, 0.06),
}
DEFAULT_MOTION = "calm"


def tune(style: MotionStyle, tuning: Tuning) -> MotionStyle:
    """Tempo z dostrojenia marki: szybciej to krótszy wjazd tekstu i mocniejszy ruch kamery."""
    speed = tuning.motion_speed
    return replace(style, zoom=style.zoom * speed, delay=style.delay / speed, entrance=style.entrance / speed)


def render(background: Path, clip: Path | None, layer: Path, size: tuple[int, int], style: MotionStyle,
           out: Path, duration: float = DURATION) -> None:
    """background: tło przycięte do rozmiaru (PNG), clip: żywe tło (MP4) albo None, layer: warstwa z tekstem."""
    width, height = size
    if clip:
        source = ["-stream_loop", "-1", "-i", str(clip)]
        motion = (f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
                  f"fps={FPS},setsar=1[bg]")
    else:
        source = ["-loop", "1", "-framerate", str(FPS), "-i", str(background)]
        # Przybliżenie przez skalowanie w każdej klatce i cięcie do środka: bez zoompan, który drga.
        motion = (f"[0:v]scale=w='trunc({width}*(1+{style.zoom}*t/{duration:.3f})/2)*2':h=-2:eval=frame,"
                  f"crop={width}:{height},setsar=1[bg]")
    slide = round(height * style.slide)
    entrance = (f"[1:v]format=rgba,fade=t=in:st={style.delay}:d={style.entrance}:alpha=1[text];"
                f"[bg][text]overlay=x=0:y='if(lt(t,{style.delay}),{slide},"
                f"{slide}*max(0,1-(t-{style.delay})/{style.entrance}))':eval=frame,format=yuv420p[out]")
    command = [ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", *source,
               "-loop", "1", "-framerate", str(FPS), "-i", str(layer),
               "-filter_complex", f"{motion};{entrance}", "-map", "[out]", "-t", f"{duration:.3f}",
               "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-an",
               "-movflags", "+faststart", str(out)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=600, check=False)
    if result.returncode != 0 or not out.is_file():
        raise MontageError("Animacja grafiki się nie udała.",
                           f"polecenie: {' '.join(command)}\n\nffmpeg:\n{result.stderr[-4000:]}")
