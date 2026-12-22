"""Kreator logo: rodzaje logo, ile powstaje w rundzie, które widać na ekranie i za ile."""

from studio.catalog.process import Option

KINDS = {"wordmark": "Logotyp", "monogram": "Monogram", "emblem": "Emblemat", "symbol": "Symbol"}
DRAWN = ("wordmark", "monogram", "symbol")  # rysuje dyrektor artystyczny jako SVG
PAINTED = ("wordmark", "emblem", "symbol")  # maluje ChatGPT, gdy jest podłączony
VECTORS = ("symbol", "symbol", "emblem", "monogram")  # z kluczem Recraft wszystkie znaki rundy rysuje Recraft
STYLES = (  # styl znaków z Recraft: nazwa i opis na ekran
    Option("geometric", "Geometryczny", "Proste bryły i równe łuki. Nowocześnie i spokojnie."),
    Option("hand", "Rysowany ręką", "Lekko nierówne, grube kształty. Ciepło i po ludzku."),
    Option("badge", "Klasyczna odznaka", "Mocny, tradycyjny rysunek jak na szyldzie rzemieślnika."),
    Option("line", "Jedna linia", "Rysunek jedną, równą kreską. Lekko i osobiście."),
)
STYLE_PROMPTS = {
    "geometric": "Style: bold modern geometric logo, simplified into a few large solid shapes with smooth even curves and clean cuts.",
    "hand": "Style: hand-drawn logo, chunky solid shapes with soft, slightly uneven edges and rounded corners, warm and human.",
    "badge": "Style: classic heritage badge logo, sturdy bold silhouette with a few confident carved cutout lines, traditional craft.",
    "line": "Style: monoline logo, drawn with one continuous thick line of even width with rounded ends, open and simple.",
}
KEEP_SCORE = 65  # od tej oceny jurora (Verdict.score) logo jest polecane
MIN_SHOWN, MAX_SHOWN = 2, 4  # tyle najlepszych z rundy widać od razu, reszta czeka w zwiniętej liście
MAX_MARKS = 60
IMAGE_QUALITY = "high"
SOURCES = {"anthropic": "Claude", "openai": "ChatGPT", "image": "ChatGPT, obraz", "recraft": "Recraft"}
# Szacunki w USD: runda w zależności od tego, kto rysuje, i jedna poprawka.
ROUND_USD = {"claude": 0.45, "openai": 0.75, "recraft": 0.60}
REFINE_USD = 0.15
