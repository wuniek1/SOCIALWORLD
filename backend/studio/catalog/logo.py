"""Kreator logo: rodzaje logo, ile powstaje w rundzie, które widać na ekranie i za ile."""

KINDS = {"wordmark": "Logotyp", "monogram": "Monogram", "emblem": "Emblemat", "symbol": "Symbol"}
DRAWN = ("wordmark", "monogram", "symbol")  # rysuje dyrektor artystyczny jako SVG
PAINTED = ("wordmark", "emblem", "symbol")  # model graficzny; logotyp tylko OpenAI, resztę przejmuje Recraft, gdy ma klucz
KEEP_SCORE = 75  # ocena 0–100, od której logo trafia na ekran
MIN_SHOWN, MAX_SHOWN = 2, 4  # najlepsze dwa widać także po słabej rundzie
MAX_MARKS = 24
IMAGE_QUALITY = "high"
SOURCES = {"anthropic": "Claude", "openai": "ChatGPT", "image": "ChatGPT, obraz", "recraft": "Recraft"}
# Szacunki w USD: runda w zależności od podłączonych usług (OpenAI, Recraft) i jedna poprawka.
ROUND_USD = {(False, False): 0.45, (True, False): 0.75, (False, True): 0.65, (True, True): 0.80}
REFINE_USD = 0.15
