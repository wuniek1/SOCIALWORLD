"""Pięć kroków procesu oraz to, co marka produkuje i gdzie publikuje."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    key: str
    name: str
    summary: str


STEPS: tuple[Step, ...] = (
    Step("brand", "Marka", "Kim jest marka, do kogo mówi i jak brzmi."),
    Step("analysis", "Analiza", "Twoje konta i konkurencja w liczbach, z raportem PDF."),
    Step("topics", "Tematy", "Codzienna lista tematów z szansą na zasięg."),
    Step("production", "Produkcja", "Scenariusz, grafika i wideo gotowe do publikacji."),
    Step("publishing", "Publikacja", "Kalendarz i kolejka publikacji."),
)

STEP_KEYS = {step.key for step in STEPS}


@dataclass(frozen=True)
class Option:
    key: str
    name: str
    hint: str = ""


PLATFORMS: tuple[Option, ...] = (
    Option("instagram", "Instagram"),
    Option("tiktok", "TikTok"),
    Option("youtube", "YouTube"),
    Option("facebook", "Facebook"),
    Option("linkedin", "LinkedIn"),
)

FORMATS: tuple[Option, ...] = (
    Option("graphics", "Grafiki i karuzele", "Posty, infografiki, karuzele"),
    Option("photos", "Zdjęcia", "Fotografie produktów, ludzi i miejsc"),
    Option("short_video", "Krótkie wideo", "Rolki, TikToki, Shorts"),
    Option("long_video", "Długie wideo", "Filmy na YouTube"),
    Option("cgi", "Wizualizacje 3D", "Packshoty i sceny CGI"),
)

PLATFORM_KEYS = {option.key for option in PLATFORMS}


@dataclass(frozen=True)
class PlatformData:
    key: str
    source: str
    automatic: bool
    note: str


PLATFORM_DATA: tuple[PlatformData, ...] = (
    PlatformData("youtube", "YouTube Data API", True, ""),
    PlatformData("instagram", "Apify", False, "Konta znajdzie wyszukiwarka. Liczby obserwujących i statystyki postów (przez Apify) dojdą w kolejnej wersji."),
    PlatformData("tiktok", "Apify", False, "Konta znajdzie wyszukiwarka. Liczby obserwujących i statystyki postów (przez Apify) dojdą w kolejnej wersji."),
    PlatformData("facebook", "Apify", False, "Konta znajdzie wyszukiwarka. Statystyki stron (przez Apify) dojdą w kolejnej wersji."),
    PlatformData("linkedin", "ręcznie", False, "LinkedIn nie udostępnia statystyk cudzych profili. Konta służą do obserwacji."),
)
FORMAT_KEYS = {option.key for option in FORMATS}

LANGUAGES: tuple[Option, ...] = (
    Option("pl", "Polski"),
    Option("en", "Angielski"),
    Option("pl_en", "Polski i angielski"),
)

TONES: tuple[Option, ...] = (
    Option("warm", "Ciepły", "Bliski, życzliwy, z lekkim humorem"),
    Option("expert", "Ekspercki", "Konkretny, rzeczowy, z danymi"),
    Option("direct", "Bezpośredni", "Krótko, wprost, bez ozdobników"),
    Option("inspiring", "Inspirujący", "Energiczny, motywujący"),
    Option("premium", "Elegancki", "Spokojny, oszczędny, premium"),
)

LANGUAGE_KEYS = {option.key for option in LANGUAGES}
TONE_KEYS = {option.key for option in TONES}
