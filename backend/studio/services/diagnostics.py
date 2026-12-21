"""Pliki diagnostyczne w data/logs: surowe odpowiedzi modeli przy nieudanych próbach (bez kluczy API)."""

from datetime import datetime
from pathlib import Path


def save(log_dir: Path, prefix: str, content: str) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / f"{prefix}-{datetime.now():%Y%m%d-%H%M%S}.txt"
    path.write_text(content, encoding="utf-8")
    return path
