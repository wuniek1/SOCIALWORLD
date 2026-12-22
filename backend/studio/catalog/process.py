"""Pięć kroków procesu oraz to, co marka produkuje i gdzie publikuje."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    key: str
    name: str
    summary: str


STEPS: tuple[Step, ...] = (
    Step("brand", "Brand Compass", "DNA marki, styl wizualny i głos."),
    Step("analysis", "Virtual Hunter", "Twoje konta i konkurencja w liczbach, z raportem PDF."),
    Step("topics", "Amber Finder", "Cotygodniowe tematy z szansą na zasięg."),
    Step("production", "Wave Studio", "Scenariusze, grafiki i rolki w stylu marki."),
    Step("publishing", "High Tide", "Kalendarz publikacji, wyniki i wnioski."),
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
OTHER_PLATFORM = "other"  # konto spoza listy (blog, Threads, newsletter): nazwa i link, wyniki wpisywane ręcznie
PLATFORM_NAMES = {option.key: option.name for option in PLATFORMS} | {OTHER_PLATFORM: "Inne konto"}
FORMAT_NAMES = {option.key: option.name for option in FORMATS}


@dataclass(frozen=True)
class PlatformData:
    key: str
    source: str
    automatic: bool
    note: str


PLATFORM_DATA: tuple[PlatformData, ...] = (
    PlatformData("youtube", "YouTube Data API", True, ""),
    PlatformData("instagram", "Apify", True, "Dane z Instagrama pobiera Apify: obserwujący, ostatnie posty, polubienia i komentarze. Instagram nie pokazuje wyświetleń, więc wynik liczymy z reakcji."),
    PlatformData("tiktok", "Apify", True, "Dane z TikToka pobiera Apify: obserwujący i 20 ostatnich filmów z wyświetleniami, polubieniami, komentarzami i udostępnieniami."),
    PlatformData("facebook", "Apify", True, "Dane z Facebooka pobiera Apify: posty z ostatnich 60 dni z reakcjami. Facebook nie podaje liczby obserwujących strony."),
    PlatformData("linkedin", "ręcznie", False, "LinkedIn nie udostępnia statystyk cudzych profili. Konta służą do obserwacji."),
    PlatformData(OTHER_PLATFORM, "ręcznie", False, "Studio nie pobiera danych z tego serwisu. Konto wybierzesz w High Tide, a wyniki publikacji wpiszesz ręcznie."),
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
