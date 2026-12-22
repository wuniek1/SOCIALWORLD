"""Tematy: przegląd gorących tematów i rynku.

1. Łowca trendów (Claude) przeszukuje sieć i robi notatki.
2. Claude wypełnia formularz tematów: źródła, oceny cząstkowe, pomysł na materiał.
3. GPT (jeśli podłączony) sprawdza w sieci, czy źródła istnieją i potwierdzają temat.
4. Aplikacja liczy wynik 0–100 i pomija tematy, które marka już widziała w ostatnich 14 dniach.
"""

import re
from datetime import timedelta
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from sqlmodel import Session, col, select

from studio.models import Brand, Report, Topic, TopicRun, TopicSettings, now
from studio.services import results, usage
from studio.services.ai import AIError, StructuredError, first_json, rating, text, tool_schema
from studio.services.llm import Brain
from studio.services.openai import OpenAIClient
from studio.services.prompts import system_prompt

WEIGHTS = {"momentum": 0.35, "fit": 0.30, "reach": 0.20, "freshness": 0.15}
VERIFICATION_FACTOR = {"potwierdzony": 1.0, "częściowo": 0.85, "niepotwierdzony": 0.5, "brak weryfikacji": 1.0}
REPEAT_WINDOW = timedelta(days=14)
REPORT_WINDOW = timedelta(days=30)
RESEARCH_SEARCHES = 5  # więcej wyszukiwań dokłada głównie koszt (wyniki trafiają do zapytania), nie tematy
MAX_VERIFIED = 6  # GPT sprawdza źródła tylko najmocniejszych tematów: te i tak trafiają do produkcji
WORD = re.compile(r"\w+")


class TopicsError(AIError):
    """Nieudany przegląd tematów: komunikat dla użytkownika i surowa odpowiedź do diagnozy."""


CATEGORIES = ("wydarzenie", "trend", "format", "badanie", "rozmowa")
CATEGORY_ALIASES = {"news": "wydarzenie", "wiadomość": "wydarzenie", "wydarzenia": "wydarzenie", "kampania": "wydarzenie",
                    "trendy": "trend", "formaty": "format", "dane": "badanie", "raport": "badanie",
                    "badania": "badanie", "dyskusja": "rozmowa", "debata": "rozmowa"}


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


class Source(BaseModel):
    title: str = Field(max_length=200)
    publisher: str = Field(max_length=120)
    url: str = Field(max_length=500)
    date: str = Field(max_length=40)

    @model_validator(mode="before")
    @classmethod
    def _tidy(cls, data):
        data = _dict(data)
        url = str(data.get("url", "")).strip()
        host = url.split("/")[2] if url.count("/") >= 2 else ""
        return {"url": url, "title": text(data.get("title"), 200, host or "Źródło"),
                "publisher": text(data.get("publisher"), 120, host or "Źródło"),
                "date": text(data.get("date"), 40, "brak daty")}

    @field_validator("url")
    @classmethod
    def _https(cls, url: str) -> str:
        if not url.startswith("https://"):
            raise ValueError("Źródło musi mieć link https.")
        return url


class Scores(BaseModel):
    momentum: int = Field(ge=0, le=100, description="Jak szybko temat rośnie teraz")
    reach: int = Field(ge=0, le=100, description="Jak duży jest zasięg i zainteresowanie")
    fit: int = Field(ge=0, le=100, description="Jak bardzo pasuje do marki i jej odbiorców")
    freshness: int = Field(ge=0, le=100, description="Jak świeży jest temat (100 = ostatnie 48 godzin)")

    @model_validator(mode="before")
    @classmethod
    def _tidy(cls, data):
        data = _dict(data)
        return {name: rating(data.get(name)) for name in ("momentum", "reach", "fit", "freshness")}


class Idea(BaseModel):
    format: str = Field(max_length=80)
    platform: str = Field(max_length=40)
    hook: str = Field(max_length=250)

    @model_validator(mode="before")
    @classmethod
    def _tidy(cls, data):
        data = _dict(data)
        return {"format": text(data.get("format"), 80, "do ustalenia"), "platform": text(data.get("platform"), 40, "do ustalenia"),
                "hook": text(data.get("hook"), 250)}


class TopicDraft(BaseModel):
    title: str = Field(max_length=200)
    summary: str = Field(max_length=700)
    why_now: str = Field(max_length=400)
    category: Literal["wydarzenie", "trend", "format", "badanie", "rozmowa"]
    sources: list[Source] = Field(min_length=1, max_length=4)
    scores: Scores
    idea: Idea

    @model_validator(mode="before")
    @classmethod
    def _tidy(cls, data):
        """Porządkujemy odpowiedź modelu; odrzucamy tylko temat bez tytułu albo bez źródła https."""
        data = _dict(data)
        category = text(data.get("category"), 40).lower()
        sources = [item for item in data.get("sources") or [] if isinstance(item, dict)
                   and str(item.get("url", "")).strip().startswith("https://")][:4]
        return {
            "title": text(data.get("title"), 200),
            "summary": text(data.get("summary"), 700),
            "why_now": text(data.get("why_now"), 400),
            "category": category if category in CATEGORIES else CATEGORY_ALIASES.get(category, "trend"),
            "sources": sources,
            "scores": data.get("scores"),
            "idea": data.get("idea"),
        }

    @field_validator("title")
    @classmethod
    def _title(cls, title: str) -> str:
        if not title:
            raise ValueError("Temat bez tytułu.")
        return title


class TopicsForm(BaseModel):
    market_summary: str = Field(max_length=1200)
    topics: list[TopicDraft] = Field(min_length=1, max_length=10)

    @model_validator(mode="before")
    @classmethod
    def _tidy(cls, data):
        """Temat, którego nie da się naprawić (brak źródła https), pomijamy; resztę zostawiamy."""
        data = _dict(data)
        items = data.get("topics")
        if isinstance(items, str):
            items = first_json(items, list) or []
        valid = []
        for item in items if isinstance(items, list) else []:
            try:
                valid.append(TopicDraft.model_validate(item))
            except ValidationError:
                continue
        return {"market_summary": text(data.get("market_summary"), 1200), "topics": valid[:10]}


FORM_SCHEMA = tool_schema(TopicsForm)


def settings_for(session: Session, brand: Brand) -> TopicSettings:
    return session.get(TopicSettings, brand.id) or TopicSettings(brand_id=brand.id)


def score(scores: Scores, verification: str) -> int:
    base = sum(getattr(scores, name) * weight for name, weight in WEIGHTS.items())
    return round(base * VERIFICATION_FACTOR.get(verification, 1.0))


def experience(session: Session, brand: Brand) -> str:
    """Co marka już wie: wyniki własnych publikacji i luki konkurencji z ostatniego raportu."""
    parts = []
    if facts := results.facts(session, brand.id):
        parts.append(f"{facts}\nWiększość tematów niech rozwija to, co zadziałało, a co najmniej dwa niech sprawdzą coś, "
                     "czego marka jeszcze nie próbowała.")
    report = session.exec(select(Report).where(Report.brand_id == brand.id, Report.status == "done",
                                               Report.created_at >= now() - REPORT_WINDOW)
                          .order_by(col(Report.created_at).desc())).first()
    if report and (gaps := (report.content or {}).get("gaps")):
        parts.append("Czego według ostatniego raportu szukają odbiorcy, a konkurencja nie daje: " + " | ".join(gaps))
    return "\n\n".join(parts)


def research_prompt(brand: Brand, focus: str, known: str = "") -> str:
    return f"""Zrób przegląd gorących tematów i rynku dla marki „{brand.name}”.
Szczególnie interesuje nas: {focus or brand.niche}
Rynek: {brand.market}.
{known}

Przeszukaj sieć: newsy, serwisy społecznościowe (YouTube, Instagram, TikTok, Facebook, LinkedIn), podcasty,
blogi, raporty i badania. Skup się na ostatnich 7 dniach. Najpierw rynek marki, potem świat.
Zanotuj:
1. Wydarzenia i tematy, o których teraz się mówi w niszy marki, z liczbami.
2. Trendy w treściach: formaty, haki i style, które teraz rosną.
3. Badania i dane rynkowe: nastroje odbiorców, zmiany zachowań, ruchy konkurencji.
Przy każdym punkcie: źródło, pełny link https i data. Podawaj tylko to, co znalazłeś.

Na koniec wybierz 6–10 najlepszych tematów i do każdego dopisz:
- dlaczego teraz: co się zmieniło w ostatnich dniach;
- kąt marki: co ta marka może powiedzieć, a konkurencja nie powie;
- człowiek i uczucie: kogo ten temat dotyka, w jakiej chwili dnia i co ma po nim poczuć;
- pomysł: format, serwis i gotowe pierwsze zdanie materiału, konkretne i zrozumiałe bez kontekstu.
Temat, w którym marka nie ma nic własnego do powiedzenia, pomiń, nawet gdy jest głośny."""


def form_prompt(notes: str) -> str:
    return f"""Na podstawie notatek wypełnij formularz przeglądu tematów.

Notatki:
{notes}

Zasady:
- Podsumowanie rynku: 3–4 zdania, co dzieje się teraz w niszy marki.
- Tematy: 6–10, każdy z 1–4 źródłami z notatek (link https, data). Nie wymyślaj linków.
- Oceny 0–100: tempo wzrostu, zasięg, dopasowanie do marki, świeżość. 80+ tylko z dowodem w notatkach (liczba, data);
  bez dowodu najwyżej 60.
- summary: co się stało i co z tego wynika dla marki (kąt marki, człowiek i uczucie z notatek). why_now: co się zmieniło.
- Pomysł: format, serwis i pierwsze zdanie przepisz z notatek dosłownie.
- Przy trudnych tematach pomysł musi być odpowiedzialny: numery pomocowe, bez opisów metod, ostrożny język."""


def verification_prompt(topics: list[TopicDraft]) -> str:
    listing = "\n\n".join(
        f"{number}. {topic.title}\n{topic.summary}\nŹródła: " + ", ".join(f"{s.publisher} {s.url} ({s.date})" for s in topic.sources)
        for number, topic in enumerate(topics, 1)
    )
    return f"""Sprawdź w sieci każdy temat: czy podane źródła istnieją i czy potwierdzają opis i daty.

{listing}

Odpowiedz wyłącznie listą JSON, jeden wpis na temat:
[{{"nr": 1, "status": "potwierdzony | częściowo | niepotwierdzony", "note": "jedno zdanie po polsku, co sprawdziłeś"}}]"""


def _verify(gpt: OpenAIClient, session: Session, brand: Brand, drafts: list[TopicDraft],
            run: TopicRun) -> dict[int, tuple[str, str]]:
    try:
        completion = gpt.research("Jesteś redaktorem weryfikującym fakty. Piszesz po polsku.",
                                  verification_prompt(drafts), search_context="low")
    except AIError as error:
        run.notes = [*run.notes, f"Weryfikacja GPT nie powiodła się: {error}"]
        return {}
    usage.record(session, brand.id, "quality_control", "topics_verification", completion)
    results = {}
    for item in first_json(completion.text, list) or []:
        status = str(item.get("status", "")).strip() if isinstance(item, dict) else ""
        if status in VERIFICATION_FACTOR and isinstance(item.get("nr"), int):
            results[item["nr"]] = (status, str(item.get("note", ""))[:300])
    if not results:
        run.notes = [*run.notes, "GPT nie zwrócił wyników weryfikacji w oczekiwanym formacie."]
    return results


def _key(title: str) -> str:
    return " ".join(WORD.findall(title.lower()))


def _seen(session: Session, brand_id: str) -> tuple[set[str], set[str]]:
    since = now() - REPEAT_WINDOW
    recent = session.exec(select(Topic).where(Topic.brand_id == brand_id, Topic.created_at >= since)).all()
    return {_key(t.title) for t in recent}, {s["url"] for t in recent for s in t.sources}


def run(session: Session, brand: Brand, run_row: TopicRun, brain: Brain, gpt: OpenAIClient | None,
        clerk: Brain | None = None) -> list[Topic]:
    """clerk: tańszy model, który przepisuje gotowy research na formularz tematów (bez nowego researchu)."""
    settings = settings_for(session, brand)
    system = system_prompt(session, brand, "trend_analyst")
    research = brain.complete(system, research_prompt(brand, settings.focus, experience(session, brand)),
                               max_searches=RESEARCH_SEARCHES,
                               country="PL" if brand.market.lower() == "polska" else "")
    usage.record(session, brand.id, "trend_analyst", "topics_research", research)
    try:
        form, completion = (clerk or brain).structured(system, form_prompt(research.text), "zapisz_tematy",
                                                       "Zapisuje przegląd tematów.", FORM_SCHEMA,
                                                       TopicsForm.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, "trend_analyst", "topics_form", error.completion)
        raise TopicsError(f"{error} Spróbuj ponownie.", error.completion.text) from error
    usage.record(session, brand.id, "trend_analyst", "topics_form", completion)

    titles, urls = _seen(session, brand.id)
    fresh = [d for d in form.topics if _key(d.title) not in titles and not {s.url for s in d.sources} & urls]
    skipped = len(form.topics) - len(fresh)
    if skipped:
        run_row.notes = [*run_row.notes, f"Pominięto tematy, które już były w ostatnich 14 dniach: {skipped}."]
    if gpt is None:
        run_row.notes = [*run_row.notes, "Podłącz OpenAI w Integracjach, żeby GPT weryfikował źródła tematów."]
    fresh.sort(key=lambda draft: score(draft.scores, "brak weryfikacji"), reverse=True)
    checked = fresh[:MAX_VERIFIED]
    verified = _verify(gpt, session, brand, checked, run_row) if gpt and checked else {}
    if gpt and len(fresh) > MAX_VERIFIED:
        run_row.notes = [*run_row.notes, f"GPT sprawdził źródła {MAX_VERIFIED} najmocniejszych tematów; "
                                         f"pozostałe ({len(fresh) - MAX_VERIFIED}) są bez weryfikacji."]

    topics = []
    for number, draft in enumerate(fresh, 1):
        status, note = verified.get(number, ("brak weryfikacji", ""))
        topic = Topic(
            brand_id=brand.id, run_id=run_row.id, title=draft.title, summary=draft.summary, why_now=draft.why_now,
            category=draft.category, score=score(draft.scores, status), score_parts=draft.scores.model_dump(),
            sources=[s.model_dump() for s in draft.sources], idea=draft.idea.model_dump(),
            verification=status, verification_note=note,
        )
        session.add(topic)
        topics.append(topic)
    run_row.market_summary = form.market_summary
    return topics


def topics_of(session: Session, brand_id: str, status: str | None) -> list[Topic]:
    query = select(Topic).where(Topic.brand_id == brand_id, Topic.created_at >= now() - timedelta(days=30))
    if status:
        query = query.where(Topic.status == status)
    return sorted(session.exec(query).all(), key=lambda t: (t.created_at.date(), t.score), reverse=True)
