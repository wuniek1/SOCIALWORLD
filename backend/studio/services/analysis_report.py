"""Raport z Analizy: dane z aplikacji plus wnioski Łowcy trendów.

Liczby w raporcie pochodzą wyłącznie z danych zapisanych w aplikacji.
Od modelu bierzemy tylko wnioski i pomysły, w ściśle sprawdzanym formacie JSON.
"""

import json
from datetime import datetime
from pathlib import Path

from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlmodel import Session, select

from studio.catalog.process import PLATFORMS
from studio.models import Brand, Channel, CompetitorCandidate
from studio.services import usage
from studio.services.channels import video_rows
from studio.services.claude import ClaudeClient, StructuredError
from studio.services.prompts import system_prompt

PLATFORM_NAMES = {option.key: option.name for option in PLATFORMS}


class ReportError(Exception):
    """Błąd z komunikatem, który można pokazać użytkownikowi."""


class Finding(BaseModel):
    title: str = Field(max_length=120)
    detail: str = Field(max_length=600)


class TopicItem(BaseModel):
    """Temat lub wydarzenie z sieci, ze źródłem i pomysłem na materiał."""

    title: str = Field(max_length=200)
    facts: str = Field(max_length=900)
    source: str = Field(max_length=120)
    url: str = Field(max_length=500)
    date: str = Field(max_length=40)
    reach: str = Field(default="brak danych", max_length=200)
    idea: str = Field(max_length=700)

    @field_validator("url")
    @classmethod
    def _https(cls, url: str) -> str:
        if not url.startswith("https://"):
            raise ValueError("Źródło musi mieć link https.")
        return url


class Trend(BaseModel):
    name: str = Field(max_length=120)
    description: str = Field(max_length=600)
    momentum: Literal["rośnie", "szczyt", "słabnie"]
    evidence: list[str] = Field(default_factory=list, max_length=4)
    links: list[str] = Field(default_factory=list, max_length=4)
    fit: int = Field(ge=0, le=100)
    how_to_use: str = Field(max_length=400)

    @field_validator("links")
    @classmethod
    def _https_only(cls, links: list[str]) -> list[str]:
        return [link for link in links if link.startswith("https://")]


class CompetitorLesson(BaseModel):
    name: str = Field(max_length=120)
    platform: str = Field(max_length=40)
    strength: str = Field(max_length=400)
    lesson: str = Field(max_length=400)


class FormatTip(BaseModel):
    format: str = Field(max_length=80)
    why: str = Field(max_length=400)


class Idea(BaseModel):
    title: str = Field(max_length=150)
    hook: str = Field(max_length=250)
    format: str = Field(max_length=80)
    platform: str = Field(max_length=40)


class ReportContent(BaseModel):
    summary: str = Field(min_length=20, max_length=1200)
    trend_of_day: str = Field(min_length=20, max_length=600)
    topics: list[TopicItem] = Field(min_length=1, max_length=8)
    findings: list[Finding] = Field(min_length=1, max_length=6)
    trends: list[Trend] = Field(min_length=1, max_length=8)
    competitors: list[CompetitorLesson] = Field(default_factory=list, max_length=10)
    gaps: list[str] = Field(default_factory=list, max_length=6)
    formats: list[FormatTip] = Field(default_factory=list, max_length=6)
    ideas: list[Idea] = Field(min_length=1, max_length=8)
    next_steps: list[str] = Field(min_length=1, max_length=5)
    reminders: list[str] = Field(default_factory=list, max_length=4)

    @field_validator("topics", mode="before")
    @classmethod
    def _verifiable_topics(cls, items: list) -> list:
        """Temat bez sprawdzalnego źródła pomijamy, reszta raportu zostaje."""
        valid = []
        for item in items if isinstance(items, list) else []:
            try:
                valid.append(TopicItem.model_validate(item))
            except ValidationError:
                continue
        return valid


def _account(session: Session, channel: Channel) -> dict:
    row = {
        "serwis": PLATFORM_NAMES.get(channel.platform, channel.platform),
        "nazwa": channel.title or channel.handle,
        "konto": channel.handle,
        "obserwujący": channel.subscribers,
        "wyświetlenia łącznie": channel.views or None,
        "liczba materiałów": channel.video_count or None,
    }
    if channel.synced_at:
        videos = sorted(video_rows(session, channel), key=lambda v: v["vs_median"] or 0, reverse=True)[:3]
        row["najlepsze materiały"] = [
            {key: value for key, value in {
                "opis": v["title"], "rodzaj": v["kind"], "link": v["url"], "wyświetlenia": v["views"],
                "polubienia": v["likes"], "komentarze": v["comments"], "udostępnienia": v["shares"],
                "wynik względem mediany konta": v["vs_median"], "dodany": v["published_at"].date().isoformat(),
            }.items() if value is not None}
            for v in videos
        ]
    return {key: value for key, value in row.items() if value not in (None, "", [])}


def collect(session: Session, brand: Brand) -> dict:
    """Wszystko, co aplikacja wie o konkurencji i własnych kontach marki."""
    channels = session.exec(select(Channel).where(Channel.brand_id == brand.id)).all()
    candidates = session.exec(select(CompetitorCandidate).where(CompetitorCandidate.brand_id == brand.id)).all()
    return {
        "konkurencja": [_account(session, c) for c in channels if c.role == "competitor"],
        "moje konta": [_account(session, c) for c in channels if c.role == "own"],
        "ostatnie wyszukiwanie": [
            {"serwis": PLATFORM_NAMES.get(c.platform, c.platform), "nazwa": c.title, "obserwujący": c.followers,
             "dlaczego": c.reason, "rodzaje treści": c.content_types}
            for c in sorted(candidates, key=lambda c: c.rank)[:10]
        ],
    }


def research_prompt(data: dict) -> str:
    return f"""Przygotuj materiał do raportu z analizy rynku i konkurencji marki.
Dane z aplikacji (JSON):
{json.dumps(data, ensure_ascii=False, default=str, indent=1)}

Przeszukaj sieć (newsy, serwisy społecznościowe, podcasty, blogi) i zanotuj:
1. Tematy i wydarzenia z ostatnich 14 dni ważne dla odbiorców marki: badania, kampanie, decyzje,
   wypowiedzi znanych osób, nowe formaty u twórców. Najpierw rynek marki, potem świat.
   Przy każdym: fakty z liczbami, nazwa źródła, pełny link https, data, zasięg (jeśli znany).
2. Trendy w formie treści: formaty, haki, dźwięki i style montażu, które teraz rosną. Przy każdym dowody i linki.
3. Obserwacje o koncie konkurencji z danych powyżej: co robi dobrze, czego brakuje.
Zapisz notatki w punktach. Podawaj tylko to, co znalazłeś, z linkami. Liczby o kontach tylko z danych powyżej."""


def report_prompt(data: dict, notes: str) -> str:
    return f"""Na podstawie notatek z researchu i danych z aplikacji wypełnij formularz raportu.

Notatki z researchu:
{notes}

Dane z aplikacji (JSON):
{json.dumps(data, ensure_ascii=False, default=str, indent=1)}

Zasady:
- Tematy: 5–7, od najważniejszego, każdy z linkiem https z notatek i konkretnym pomysłem na materiał
  (format, tytuł lub hasło, gdzie opublikować). Gdy nie znasz zasięgu, wpisz „brak danych”.
- Trendy: 4–6, od najlepiej dopasowanego do marki. Wnioski: 3–5. Pomysły: 5. Następne kroki: 3.
- Liczby o kontach tylko z danych z aplikacji. Nie wymyślaj linków.
- Przy trudnych tematach (np. samobójstwa, przemoc, zdrowie psychiczne) dodaj przypomnienie o odpowiedzialnej
  komunikacji: numery pomocowe, brak opisów metod, ostrożny język. Przy polityce: neutralny, niepartyjny ton."""


def _inline_refs(schema: dict) -> dict:
    """Schemat bez odwołań $ref: wklejamy definicje w miejsca użycia."""
    definitions = schema.get("$defs", {})

    def resolve(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return resolve(definitions[node["$ref"].rsplit("/", 1)[-1]])
            return {key: resolve(value) for key, value in node.items() if key != "$defs"}
        if isinstance(node, list):
            return [resolve(item) for item in node]
        return node

    return resolve(schema)


REPORT_SCHEMA = _inline_refs(ReportContent.model_json_schema())


def _save_failure(log_dir: Path, raw: str) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    (log_dir / f"raport-{datetime.now():%Y%m%d-%H%M%S}.txt").write_text(raw, encoding="utf-8")


def write(session: Session, brand: Brand, claude: ClaudeClient, log_dir: Path) -> tuple[ReportContent, dict]:
    data = collect(session, brand)
    if not data["konkurencja"] and not data["ostatnie wyszukiwanie"]:
        raise ReportError("Najpierw znajdź albo dodaj konkurencję. Raport potrzebuje danych do analizy.")
    system = system_prompt(session, brand, "trend_analyst")
    research = claude.complete(system, research_prompt(data), max_searches=8,
                               country="PL" if brand.market.lower() == "polska" else "")
    usage.record(session, brand.id, "trend_analyst", "analysis_research", research)

    try:
        content, completion = claude.structured(system, report_prompt(data, research.text), "zapisz_raport",
                                                "Zapisuje gotowy raport z analizy.", REPORT_SCHEMA)
    except StructuredError as error:
        usage.record(session, brand.id, "trend_analyst", "analysis_report", error.completion)
        _save_failure(log_dir, error.completion.text)
        raise ReportError(f"{error} Spróbuj ponownie.") from error
    usage.record(session, brand.id, "trend_analyst", "analysis_report", completion)
    try:
        return ReportContent.model_validate(content), data
    except ValidationError as error:
        _save_failure(log_dir, json.dumps(content, ensure_ascii=False, indent=1) + "\n\n" + str(error))
        raise ReportError("Raport był niekompletny. Spróbuj ponownie; szczegóły zapisano w folderze data/logs.") from error
