"""Cennik domyślny w USD, sprawdzony w cennikach dostawców 21 grudnia 2026.

Ceny się zmieniają, więc każdą można nadpisać w aplikacji (ekran Koszty → Cennik).
"""

from dataclasses import dataclass

CHECKED_ON = "21 grudnia 2026"


@dataclass(frozen=True)
class Price:
    key: str
    label: str
    unit: str
    usd: float


PRICES: tuple[Price, ...] = (
    Price("claude-sonnet-5-5:input", "Claude Sonnet 5.5: tekst wysłany", "1 mln tokenów", 2.0),
    Price("claude-sonnet-5-5:output", "Claude Sonnet 5.5: tekst napisany", "1 mln tokenów", 10.0),
    Price("claude-sonnet-5-5:cache_read", "Claude Sonnet 5.5: tekst z pamięci podręcznej", "1 mln tokenów", 0.10),
    Price("claude-sonnet-5-5:cache_write", "Claude Sonnet 5.5: zapis do pamięci podręcznej", "1 mln tokenów", 2.5),
    Price("claude-opus-5-6:input", "Claude Opus 5.6 (logo): tekst wysłany", "1 mln tokenów", 4.0),
    Price("claude-opus-5-6:output", "Claude Opus 5.6 (logo): tekst napisany", "1 mln tokenów", 20.0),
    Price("claude-opus-5-6:cache_read", "Claude Opus 5.6: tekst z pamięci podręcznej", "1 mln tokenów", 0.20),
    Price("claude-opus-5-6:cache_write", "Claude Opus 5.6: zapis do pamięci podręcznej", "1 mln tokenów", 5.0),
    Price("claude-haiku-5-5:input", "Claude Haiku 5.5 (formularze): tekst wysłany", "1 mln tokenów", 0.10),
    Price("claude-haiku-5-5:output", "Claude Haiku 5.5 (formularze): tekst napisany", "1 mln tokenów", 0.50),
    Price("claude-haiku-5-5:cache_read", "Claude Haiku 5.5: tekst z pamięci podręcznej", "1 mln tokenów", 0.01),
    Price("claude-haiku-5-5:cache_write", "Claude Haiku 5.5: zapis do pamięci podręcznej", "1 mln tokenów", 0.125),
    Price("anthropic:web_search", "Claude: wyszukiwanie w sieci", "1000 wyszukiwań", 10.0),
    Price("gpt-6.3-astra:input", "GPT-6.3 Astra: tekst wysłany", "1 mln tokenów", 8.0),
    Price("gpt-6.3-astra:output", "GPT-6.3 Astra: tekst napisany", "1 mln tokenów", 40.0),
    Price("gpt-6.3-astra:cache_read", "GPT-6.3 Astra: tekst z pamięci podręcznej", "1 mln tokenów", 0.8),
    # Wcześniej używany model: ceny zostają, żeby koszty z poprzednich miesięcy liczyły się poprawnie.
    Price("gpt-6-astra:input", "GPT-6 Astra (do wersji 0.17.0): tekst wysłany", "1 mln tokenów", 10.0),
    Price("gpt-6-astra:output", "GPT-6 Astra (do wersji 0.17.0): tekst napisany", "1 mln tokenów", 50.0),
    Price("openai:web_search", "GPT: wyszukiwanie w sieci", "1000 wyszukiwań", 10.0),
    Price("gpt-image-2.5-flare:input", "Obrazy OpenAI: opis obrazu", "1 mln tokenów", 5.0),
    Price("gpt-image-2.5-flare:output", "Obrazy OpenAI: wygenerowany obraz", "1 mln tokenów", 30.0),
    Price("elevenlabs:tts", "ElevenLabs: lektor", "1000 znaków", 0.08),
    Price("elevenlabs:music", "ElevenLabs: muzyka", "1 minuta", 0.15),
    Price("apify:instagram", "Apify: profil Instagrama", "1000 wyników", 2.6),
    Price("apify:tiktok", "Apify: film z TikToka", "1000 wyników", 5.0),
    Price("apify:facebook", "Apify: post z Facebooka", "1000 wyników", 5.0),
)

PER_UNIT = {"1 mln tokenów": 1_000_000, "1000 wyszukiwań": 1000, "1000 wyników": 1000, "1000 znaków": 1000,
            "1 minuta": 60}
PRICES_BY_KEY = {price.key: price for price in PRICES}
