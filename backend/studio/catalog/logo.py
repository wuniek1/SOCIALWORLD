"""Kreator logo: rodzaje logo, ile powstaje w rundzie, które widać na ekranie i za ile."""

KINDS = {"wordmark": "Logotyp", "monogram": "Monogram", "emblem": "Emblemat", "symbol": "Symbol"}
DRAWN = ("wordmark", "monogram", "symbol")  # rysuje dyrektor artystyczny jako SVG
PAINTED = ("wordmark", "emblem", "symbol")  # maluje ChatGPT, gdy jest podłączony
# Z kluczem Recraft wszystkie znaki rundy rysuje Recraft: po dwa pomysły z każdego rodzaju, każdy w kilku wersjach.
VECTORS = ("monogram", "monogram", "emblem", "emblem", "symbol", "symbol")
VERSIONS = 2
KEEP_SCORE = 65  # od tej oceny jurora (Verdict.score) logo jest polecane
MIN_SHOWN, MAX_SHOWN = 2, 4  # tyle najlepszych z rundy widać od razu, reszta czeka w zwiniętej liście
MAX_MARKS = 60
IMAGE_QUALITY = "high"
SOURCES = {"anthropic": "Claude", "openai": "ChatGPT", "image": "ChatGPT, obraz", "recraft": "Recraft"}
# Szacunki w USD: runda w zależności od tego, kto rysuje, i jedna poprawka.
ROUND_USD = {"claude": 0.45, "openai": 0.75, "recraft": 1.30}
REFINE_USD = 0.15
