"""Układy grafik marki: gdzie stoi tekst i jaką część obrazu generator ma zostawić spokojną."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Layout:
    """Układ grafiki marki: gdzie stoi tekst i jaką część obrazu ma zostawić spokojną generator."""

    label: str
    description: str
    calm_area: str  # wskazówka dla Grafika (po polsku), gdzie obraz ma zostawić miejsce na tekst


LAYOUTS = {
    "panel": Layout("Panel", "Tekst na pasie w kolorze marki u dołu, obraz nad nim. Czytelny na każdym tle.",
                    "spokojna dolna część kadru (ok. 40%) bez ważnych elementów, bo tam pojawi się tekst"),
    "editorial": Layout("Magazyn", "Duży nagłówek u góry na przyciemnionym obrazie, jak okładka magazynu.",
                        "spokojna, ciemniejsza górna część kadru (ok. 45%) bez ważnych elementów, główny motyw niżej"),
    "statement": Layout("Hasło", "Wielki nagłówek na środku, obraz przyciemniony kolorem marki. Mocne tezy i liczby.",
                        "nastrojowy obraz z mało szczegółowym, jednolitym środkiem, bo na całym kadrze będzie "
                        "duży napis"),
    "split": Layout("Podział", "Obraz w górnej części, pod nim pole w kolorze marki z tekstem. Obraz niczym "
                    "niezasłonięty.", "główny motyw w centrum górnej połowy kadru; dolna część zostanie zakryta"),
}
DEFAULT_LAYOUT = "panel"
