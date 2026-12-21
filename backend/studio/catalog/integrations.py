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
    "data": "Dane i analityka",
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
    Provider("youtube", "YouTube", "data",
             "Wyszukiwanie filmów i statystyki publicznych kanałów.",
             "Klucz YouTube Data API v3 z Google Cloud.",
             "https://console.cloud.google.com/apis/library/youtube.googleapis.com"),
    Provider("apify", "Apify", "data",
             "Dane kont z Instagrama, TikToka i Facebooka: obserwujący, posty i reakcje. Płatne w Apify za wynik.",
             "Token API z ustawień konta Apify.",
             "https://console.apify.com/settings/integrations"),
    Provider("vidiq", "vidIQ", "data",
             "Słowa kluczowe i trendy YouTube przez MCP.",
             "Adres serwera MCP i token vidIQ.",
             "https://vidiq.com", available=False),
)

PROVIDERS_BY_KEY = {provider.key: provider for provider in PROVIDERS}
