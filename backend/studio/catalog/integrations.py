"""Katalog integracji: co każda daje, czego potrzebuje i jak ją sprawdzić."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Provider:
    key: str
    name: str
    category: str
    gives: str
    needs: str
    help_url: str
    required: bool = False
    available: bool = True


CATEGORIES = {
    "ai": "Modele AI",
    "media": "Grafika, wideo, głos i muzyka",
    "data": "Dane i analityka",
    "publishing": "Publikacja",
}

PROVIDERS: tuple[Provider, ...] = (
    Provider("anthropic", "Claude (Anthropic)", "ai",
             "Wyszukiwanie konkurencji w całym internecie, pisanie i research.",
             "Klucz API zaczynający się od sk-ant-.",
             "https://console.anthropic.com/settings/keys", required=True),
    Provider("openai", "ChatGPT (OpenAI)", "ai",
             "Weryfikacja tematów i źródeł w sieci (GPT), druga opinia przy scenariuszach.",
             "Klucz API zaczynający się od sk-.",
             "https://platform.openai.com/api-keys"),
    Provider("higgsfield", "Higgsfield", "media",
             "Klipy wideo AI do rolek (Kling 3.0). Płatne w Higgsfield za udany klip, osobno od planu na higgsfield.ai.",
             "Klucz API w postaci ID:SECRET z open.higgsfield.ai (API Keys). Wymaga doładowania salda API.",
             "https://open.higgsfield.ai/api-keys"),
    Provider("elevenlabs", "ElevenLabs", "media",
             "Polski lektor do rolek i muzyka z licencją komercyjną. Płatne za znaki i minuty muzyki.",
             "Klucz API z ustawień ElevenLabs (uprawnienia: Text to Speech, Voices, Music).",
             "https://elevenlabs.io/app/settings/api-keys"),
    Provider("recraft", "Recraft", "media",
             "Rysuje wszystkie znaki w kreatorze logo, od razu jako wektor. Nieobowiązkowe. Ok. 0,32 USD za rundę czterech znaków z salda API.",
             "Klucz z portalu API Recraft (API tokens). Wymaga doładowania salda API, osobnego od planu Recraft Studio.",
             "https://www.recraft.ai/app/api/api-keys"),
    Provider("youtube", "YouTube", "data",
             "Wyszukiwanie filmów i statystyki publicznych kanałów.",
             "Klucz YouTube Data API v3 z Google Cloud.",
             "https://console.cloud.google.com/apis/library/youtube.googleapis.com"),
    Provider("apify", "Apify", "data",
             "Dane kont z Instagrama, TikToka i Facebooka: obserwujący, posty i reakcje. Płatne w Apify za wynik.",
             "Token API z ustawień konta Apify.",
             "https://console.apify.com/settings/integrations"),
    Provider("zernio", "Zernio", "publishing",
             "Publikacja z High Tide na Twoje konta: Instagram, TikTok, YouTube, Facebook i LinkedIn. "
             "Dwa konta są bezpłatne, kolejne kosztują w Zernio do 6 USD miesięcznie.",
             "Klucz API z zernio.com, zaczynający się od sk_. Konta połączysz potem w Moich kontach.",
             "https://zernio.com/dashboard/api-keys"),
    Provider("vidiq", "vidIQ", "data",
             "Słowa kluczowe i trendy YouTube przez MCP.",
             "Adres serwera MCP i token vidIQ.",
             "https://vidiq.com", available=False),
)

PROVIDERS_BY_KEY = {provider.key: provider for provider in PROVIDERS}
