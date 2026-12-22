"""Układy grafik marki: gdzie stoi tekst i jaką część obrazu generator ma zostawić spokojną."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Layout:
    """Układ grafiki marki: gdzie stoi tekst i jaką część obrazu ma zostawić spokojną generator."""

    label: str
    description: str
    calm_area: str  # po angielsku, do promptu obrazu: gdzie zostawić miejsce na tekst


LAYOUTS = {
    "panel": Layout("Panel", "Tekst na pasie w kolorze marki u dołu, obraz nad nim. Czytelny na każdym tle.",
                    "the bottom 40% of the frame is calm and holds no important elements"),
    "editorial": Layout("Magazyn", "Duży nagłówek u góry na przyciemnionym obrazie, jak okładka magazynu.",
                        "the top 45% of the frame is calm and darker, with the main subject below it"),
    "statement": Layout("Hasło", "Wielki nagłówek na środku, obraz przyciemniony kolorem marki. Mocne tezy i liczby.",
                        "an even, low-detail middle of the frame, with interest at the edges"),
    "split": Layout("Podział", "Obraz w górnej części, pod nim pole w kolorze marki z tekstem. Obraz niczym "
                    "niezasłonięty.", "the main subject sits in the center of the upper half; the lower part will be covered"),
}
DEFAULT_LAYOUT = "panel"
