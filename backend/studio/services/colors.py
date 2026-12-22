"""Kolory marki: zamiana na RGB i czytelność według WCAG."""

Rgb = tuple[int, int, int]
WHITE, INK = "#FFFFFF", "#1B1B18"
READABLE = 4.5  # WCAG AA dla zwykłego tekstu


def rgb(color: str, fallback: str = INK) -> Rgb:
    value = (color or fallback).lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def luminance(color: Rgb) -> float:
    def channel(value: int) -> float:
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(v) for v in color)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(first: str, second: str) -> float:
    light, dark = sorted((luminance(rgb(first)), luminance(rgb(second))), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def readable(color: str, background: str) -> str:
    """Ten sam odcień, przyciemniany albo rozjaśniany tylko tyle, żeby był czytelny na podanym tle."""
    target = 0 if luminance(rgb(background)) > 0.18 else 255
    for step in range(0, 101, 5):
        mixed = "#{:02X}{:02X}{:02X}".format(*(round(v + (target - v) * step / 100) for v in rgb(color)))
        if contrast(mixed, background) >= READABLE:
            return mixed
    return INK if target == 0 else WHITE
