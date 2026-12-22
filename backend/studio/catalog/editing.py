"""Gotowe zestawy edytora wideo: efekty kolorów, ramki, ruch kadru, przejścia, wejścia warstw i wygląd tekstu.

Podgląd w przeglądarce i montaż ffmpeg czytają te same liczby, więc plik wygląda tak jak podgląd.
"""

from dataclasses import dataclass

TRANSITION_SECONDS = 0.4
ENTRANCE_SECONDS = 0.4
SLIDE = 0.08  # skąd wjeżdża warstwa: przesunięcie względem kadru
DRIFT = 0.12  # o ile przybliża się kadr przy najeździe i odjeździe
CUT_AFTER = 2.6  # od tej długości ujęcie ze skokami dostaje cięcia z przybliżeniem
CUT_EVERY = 1.8
PUNCH_IN = 1.14


@dataclass(frozen=True)
class Effect:
    """matrix: trzy wiersze (R, G, B) po cztery liczby: udział R, G, B i stałe przesunięcie (0–1)."""

    label: str
    matrix: tuple[float, ...] = ()


def _saturated(amount: float, gain: tuple[float, float, float] = (1, 1, 1), contrast: float = 1.0,
               lift: float = 0.0) -> tuple[float, ...]:
    """Nasycenie, wzmocnienie kanałów, kontrast wokół środka skali i podniesienie czerni."""
    luma = (0.2126, 0.7152, 0.0722)
    rows = []
    for channel in range(3):
        rows += [round(gain[channel] * contrast * (luma[i] * (1 - amount) + (amount if i == channel else 0)), 4)
                 for i in range(3)]
        rows.append(round((1 - contrast) / 2 + lift, 4))
    return tuple(rows)


EFFECTS = {
    "none": Effect("Bez efektu"),
    "warm": Effect("Ciepły", _saturated(1.08, (1.07, 1.01, 0.87))),
    "cool": Effect("Chłodny", _saturated(0.9, (0.93, 1.0, 1.09))),
    "vivid": Effect("Żywy", _saturated(1.3, contrast=1.06)),
    "contrast": Effect("Kontrast", _saturated(1.0, contrast=1.25)),
    "soft": Effect("Miękki", _saturated(0.85, contrast=0.84, lift=0.04)),
    "mono": Effect("Czarno-biały", _saturated(0.0, contrast=1.1)),
}


@dataclass(frozen=True)
class Frame:
    """Ramka zdjęcia albo filmu na warstwie; miary względem szerokości warstwy. color: accent albo white."""

    label: str
    border: float = 0.0
    radius: float = 0.0
    color: str = ""
    square: bool = False


FRAMES = {
    "none": Frame("Bez ramki"),
    "accent": Frame("Kolor marki", 0.025, 0.0, "accent"),
    "white": Frame("Biała", 0.035, 0.0, "white"),
    "rounded": Frame("Zaokrąglona", 0.0, 0.07),
    "circle": Frame("Koło", 0.02, 0.5, "accent", square=True),
}

MOTIONS = {"none": "Bez ruchu", "in": "Najazd", "out": "Odjazd", "punch": "Skoki"}
# Klucz to nazwa przejścia w ffmpeg (xfade); cut: zwykłe cięcie.
TRANSITIONS = {"cut": "Cięcie", "fade": "Przenikanie", "fadeblack": "Przez czerń", "slideleft": "Przesunięcie"}
ENTRANCES = {"none": "Od razu", "fade": "Zanikanie", "up": "Z dołu", "side": "Z boku"}
LOOKS = {"outline": "Z obrysem", "hook": "Z podkreśleniem", "panel": "Na tle", "plain": "Bez obrysu"}
TEXT_COLORS = {"white": "Biały", "ink": "Ciemny", "accent": "Akcent marki", "primary": "Kolor marki"}
