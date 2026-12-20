"""Raport z Analizy: dane z aplikacji plus wnioski Łowcy trendów.

Liczby w raporcie pochodzą wyłącznie z danych zapisanych w aplikacji.
Od modelu bierzemy tylko wnioski i pomysły, w ściśle sprawdzanym formacie JSON.
"""

import json
import re

from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlmodel import Session, select

from studio.catalog.process import PLATFORMS
from studio.models import Brand, Channel, CompetitorCandidate
from studio.services import usage
from studio.services.channels import video_rows
from studio.services.claude import ClaudeClient
from studio.services.prompts import system_prompt

PLATFORM_NAMES = {option.key: option.name for option in PLATFORMS}
JSON_OBJECT = re.compile(r"\{.*\}", re.DOTALL)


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


def prompt_for(data: dict) -> str:
    return f"""Przygotuj wnioski do raportu z analizy konkurencji marki.
Dane z aplikacji (JSON):
{json.dumps(data, ensure_ascii=False, default=str, indent=1)}

Przeszukaj sieć (newsy, serwisy społecznościowe, podcasty, blogi) i znajdź:
1. Tematy i wydarzenia z ostatnich 14 dni, ważne dla odbiorców marki: badania, kampanie, decyzje,
   wypowiedzi znanych osób, nowe formaty u twórców. Najpierw rynek marki, potem świat.
   Do każdego tematu: fakty z liczbami, nazwa źródła, link, data, zasięg (jeśli go znasz, inaczej „brak danych”)
   i konkretny pomysł na materiał dla marki (format, tytuł lub hasło, gdzie opublikować).
2. Trendy w formie treści: formaty, haki, dźwięki i style montażu, które teraz rosną w serwisach społecznościowych.
Podawaj tylko informacje i linki, które znalazłeś. Liczby o kontach podawaj tylko z danych powyżej.
Przy trudnych tematach (np. samobójstwa, przemoc, zdrowie psychiczne) dodaj przypomnienie o odpowiedzialnej
komunikacji: numery pomocowe, brak opisów metod, ostrożny język. Przy polityce: neutralny, niepartyjny ton.
Odpowiedz wyłącznie obiektem JSON w tym formacie:
{{"summary": "3–4 zdania: najważniejszy wniosek i co marka ma zrobić",
 "trend_of_day": "2–3 zdania: najważniejszy temat teraz i jak marka ma się wobec niego ustawić",
 "topics": [{{"title": "kto i co, np. instytucja i nazwa kampanii", "facts": "2–3 zdania z liczbami",
   "source": "nazwa serwisu", "url": "https://…", "date": "np. 9 grudnia", "reach": "brak danych",
   "idea": "konkretny pomysł na materiał"}}],
 "findings": [{{"title": "krótki tytuł", "detail": "2–3 zdania z odwołaniem do konkretnych kont lub liczb"}}],
 "trends": [{{"name": "nazwa trendu", "description": "na czym polega, 2 zdania",
   "momentum": "rośnie | szczyt | słabnie", "evidence": ["konkretny dowód: konto, liczba, przykład"],
   "links": ["https://… przykład"], "fit": 0-100, "how_to_use": "jak marka może to wykorzystać"}}],
 "competitors": [{{"name": "konto", "platform": "serwis", "strength": "co robi dobrze", "lesson": "czego się nauczyć"}}],
 "gaps": ["temat lub format, którego konkurencja nie wykorzystuje"],
 "formats": [{{"format": "np. rolka 20 s", "why": "dlaczego działa w tej niszy"}}],
 "ideas": [{{"title": "temat", "hook": "pierwsze zdanie", "format": "format", "platform": "serwis"}}],
 "next_steps": ["konkretny krok na najbliższy tydzień"],
 "reminders": ["zasada odpowiedzialnej komunikacji, jeśli dotyczy"]}}
Tematy: 5–7, od najważniejszego. Wnioski: 3–5. Trendy: 4–6, od najlepiej dopasowanego. Pomysły: 5.
Następne kroki: 3. Przypomnienia tylko wtedy, gdy są potrzebne."""


def parse(text: str) -> ReportContent:
    match = JSON_OBJECT.search(text)
    if not match:
        raise ReportError("Łowca trendów nie zwrócił raportu w oczekiwanym formacie. Spróbuj ponownie.")
    try:
        return ReportContent.model_validate(json.loads(match.group(0)))
    except (json.JSONDecodeError, ValidationError) as error:
        raise ReportError("Odpowiedź Łowcy trendów była niekompletna. Spróbuj ponownie.") from error


def write(session: Session, brand: Brand, claude: ClaudeClient) -> tuple[ReportContent, dict]:
    data = collect(session, brand)
    if not data["konkurencja"] and not data["ostatnie wyszukiwanie"]:
        raise ReportError("Najpierw znajdź albo dodaj konkurencję. Raport potrzebuje danych do analizy.")
    completion = claude.complete(system_prompt(session, brand, "trend_analyst"), prompt_for(data), max_searches=8,
                                 country="PL" if brand.market.lower() == "polska" else "")
    usage.record(session, brand.id, "trend_analyst", "analysis_report", completion)
    return parse(completion.text), data
