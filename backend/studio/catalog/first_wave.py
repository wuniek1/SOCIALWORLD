"""First Wave: krok przed falą, w którym powstaje nowa marka. Nazwa, hasło i widełki kosztu są tylko tutaj."""

from studio.catalog.process import Option

NAME = "First Wave"
MOTTO = "Przygotuj swoją markę na pierwszą falę"
COST_USD = (0.15, 0.45)  # szacunek dla jednej marki: research, 3 kierunki z nazwami i Załoga

FEELINGS: tuple[Option, ...] = (
    Option("close", "Bliska"),
    Option("bold", "Odważna"),
    Option("calm", "Spokojna"),
    Option("premium", "Elegancka"),
    Option("playful", "Zabawna"),
    Option("expert", "Ekspercka"),
    Option("raw", "Surowa"),
    Option("natural", "Naturalna"),
    Option("tech", "Nowoczesna"),
)
FEELING_NAMES = {option.key: option.name for option in FEELINGS}
MAX_FEELINGS = 3
