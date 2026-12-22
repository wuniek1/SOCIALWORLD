"""Pliki diagnostyczne w data/logs: surowe odpowiedzi modeli przy nieudanych próbach (bez kluczy API)."""

import re
from datetime import datetime
from pathlib import Path

# Druga linia obrony: gdyby odpowiedź dostawcy albo błąd zawierały klucz, w logu zostaje tylko jego koniec.
SECRET = re.compile(r"(sk-ant-[\w-]{6,}|sk-[\w-]{16,}|sk_\w{16,}|AIza[\w-]{20,}|apify_api_\w{10,}|Bearer\s+[\w.\-]{12,}"
                    r"|(?:sig|signature|x-amz-signature|x-amz-credential)=[^&\s\"']+"
                    r"|(?:api[_-]?key|token|secret|password)[\"']?\s*[:=]\s*[\"']?[\w.\-:]{8,})", re.IGNORECASE)


def redact(text: str) -> str:
    return SECRET.sub(lambda match: f"[ukryto …{match.group(0)[-4:]}]", text)


def save(log_dir: Path, prefix: str, content: str) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / f"{prefix}-{datetime.now():%Y%m%d-%H%M%S}.txt"
    path.write_text(redact(content), encoding="utf-8")
    return path
