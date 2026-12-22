"""Odbiorcy marki: segmenty i persony do pisania treści pod odbiorcę i do targetowania reklam.

Segmenty proponuje Strateg marki (z Brand DNA i danych z Analizy), można je dopisać ręcznie albo wczytać z CSV.
Opis targetowania dla Meta Ads i TikTok Ads to ściąga do Menedżera reklam: nazwy zainteresowań trzeba tam
wybrać z listy serwisu.
"""

import csv
import io
import json

from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session, col, select

from studio.models import AudienceSegment, Brand, Partner, ProductionItem
from studio.services import analysis_report, costs, usage
from studio.services.ai import StructuredError, Tolerant, tool_schema
from studio.services.llm import Brain
from studio.services.prompts import system_prompt

LISTS = ("genders", "locations", "interests", "pains", "motivations", "platforms", "angles", "exclusions")
MAX_SEGMENTS = 12
CSV_COLUMNS = {
    "nazwa": "name", "persona": "persona", "wiek_od": "age_min", "wiek_do": "age_max", "plec": "genders",
    "lokalizacje": "locations", "zainteresowania": "interests", "problemy": "pains", "motywacje": "motivations",
    "serwisy": "platforms", "katy": "angles", "wykluczenia": "exclusions", "priorytet": "priority",
}
LABELS = {
    "genders": "Płeć", "locations": "Lokalizacje", "interests": "Zainteresowania", "pains": "Problemy i obawy",
    "motivations": "Motywacje", "platforms": "Serwisy", "angles": "Jak do nich mówić", "exclusions": "Wykluczenia",
}


class AudienceError(ValueError):
    """Komunikat dla użytkownika."""


def _items(value, limit: int = 12) -> list[str]:
    if isinstance(value, str):
        value = value.replace(";", ",").split(",")
    if not isinstance(value, list):
        return []
    return [str(item).strip()[:80] for item in value if str(item).strip()][:limit]


class SegmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    persona: str = Field(default="", max_length=600)
    age_min: int | None = Field(default=None, ge=13, le=99)
    age_max: int | None = Field(default=None, ge=13, le=99)
    genders: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    pains: list[str] = Field(default_factory=list)
    motivations: list[str] = Field(default_factory=list)
    platforms: list[str] = Field(default_factory=list)
    angles: list[str] = Field(default_factory=list)
    exclusions: list[str] = Field(default_factory=list)
    priority: int = Field(default=2, ge=1, le=3)

    @field_validator(*LISTS, mode="before")
    @classmethod
    def _lists(cls, value) -> list[str]:
        return _items(value)

    @field_validator("age_min", "age_max", "priority", mode="before")
    @classmethod
    def _number(cls, value):
        text = str(value or "").strip()
        return int(text) if text.isdigit() else (None if text == "" else value)


class ProposedSegment(SegmentIn, Tolerant):
    pass


class SegmentsForm(Tolerant):
    segments: list[ProposedSegment] = Field(min_length=1, max_length=5)


SCHEMA = tool_schema(SegmentsForm)


def segments_of(session: Session, brand_id: str, include_proposed: bool = True) -> list[AudienceSegment]:
    statuses = ("active", "proposed") if include_proposed else ("active",)
    return list(session.exec(select(AudienceSegment).where(AudienceSegment.brand_id == brand_id,
                                                           col(AudienceSegment.status).in_(statuses))
                             .order_by(col(AudienceSegment.priority), col(AudienceSegment.id))).all())


def _check_ages(data: SegmentIn) -> None:
    if data.age_min and data.age_max and data.age_min > data.age_max:
        raise AudienceError("Wiek „od” musi być mniejszy niż „do”.")


def create(session: Session, brand_id: str, data: SegmentIn, source: str = "user",
           status: str = "active") -> AudienceSegment:
    _check_ages(data)
    if len(segments_of(session, brand_id)) >= MAX_SEGMENTS:
        raise AudienceError(f"Marka ma już {MAX_SEGMENTS} segmentów. Zarchiwizuj któryś, żeby dodać nowy.")
    segment = AudienceSegment(brand_id=brand_id, source=source, status=status, **data.model_dump())
    session.add(segment)
    session.commit()
    session.refresh(segment)
    return segment


def update(session: Session, segment: AudienceSegment, data: SegmentIn) -> None:
    _check_ages(data)
    for field, value in data.model_dump().items():
        setattr(segment, field, value)
    session.add(segment)
    session.commit()


def remove(session: Session, segment: AudienceSegment) -> None:
    """Materiały i partnerzy przypisani do segmentu zostają, tylko bez tego przypisania."""
    for item in session.exec(select(ProductionItem).where(ProductionItem.segment_id == segment.id)).all():
        item.segment_id = None
        session.add(item)
    for partner in session.exec(select(Partner).where(Partner.brand_id == segment.brand_id)).all():
        if segment.id in partner.segment_ids:
            partner.segment_ids = [i for i in partner.segment_ids if i != segment.id]
            session.add(partner)
    session.delete(segment)
    session.commit()


def describe(segment: AudienceSegment) -> str:
    """Opis segmentu dla agentów piszących treści."""
    lines = [f"Odbiorca: {segment.name}. {segment.persona}".strip()]
    if segment.age_min or segment.age_max:
        lines.append(f"Wiek: {segment.age_min or '?'}–{segment.age_max or '?'}.")
    for field in ("genders", "locations", "interests", "pains", "motivations", "angles"):
        values = getattr(segment, field)
        if values:
            lines.append(f"{LABELS[field]}: {', '.join(values)}.")
    return "\n".join(lines)


def targeting(segment: AudienceSegment) -> dict:
    """Ściąga targetowania reklam: ustawienia do przepisania w Menedżerze reklam Meta i TikTok."""
    age = f"{segment.age_min or 18}–{segment.age_max or '65+'}"
    genders = ", ".join(segment.genders) or "wszyscy"
    locations = ", ".join(segment.locations) or "Polska"
    common = {"Wiek": age, "Płeć": genders, "Lokalizacje": locations}
    return {
        "meta": {**common, "Szczegółowe targetowanie (zainteresowania)": segment.interests,
                 "Wykluczenia": segment.exclusions,
                 "Umiejscowienia": "Reels i Stories (pion 9:16)" if {"instagram", "facebook"} & set(segment.platforms)
                 else "automatyczne"},
        "tiktok": {**common, "Zainteresowania i zachowania": segment.interests, "Wykluczenia": segment.exclusions},
        "hint": "Zainteresowania wybierz w Menedżerze reklam z listy serwisu (nazwy mogą się różnić). "
                "Zacznij od szerszej grupy i zawężaj według wyników.",
    }


def _context(session: Session, brand: Brand) -> str:
    """Dane z Analizy i wyników publikacji dla Stratega (bez danych osób)."""
    data = analysis_report.collect(session, brand)
    return json.dumps(data, ensure_ascii=False, default=str)[:12000]


def propose(session: Session, brand: Brand, strategist: Brain) -> list[AudienceSegment]:
    """Strateg proponuje 3–5 segmentów; trafiają jako propozycje do akceptacji."""
    costs.ensure_budget(session, brand.id)
    existing = ", ".join(s.name for s in segments_of(session, brand.id)) or "brak"
    prompt = f"""Zaproponuj 3–5 segmentów odbiorców (person) marki „{brand.name}” na podstawie Brand DNA i danych poniżej.
Segmenty mają się wyraźnie różnić (sytuacja życiowa, potrzeby, serwisy), a nie tylko wiekiem. Każdy to człowiek, którego
da się rozpoznać w tłumie: jedna scena z jego dnia mówi więcej niż lista cech.
Dla każdego: name (krótka nazwa), persona (2–3 zdania: kim jest, scena, w której potrzebuje
marki, czego szuka i co go powstrzymuje), age_min, age_max,
genders (puste, gdy wszyscy), locations, interests (zainteresowania przydatne w targetowaniu reklam), pains (konkretne
problemy i obawy jego językiem, np. „boi się, że wyjdzie na laika”), motivations,
platforms (z: instagram, tiktok, youtube, facebook, linkedin), angles (2–4 kąty treści: teza, z którą
się utożsami albo pokłóci, a nie sam temat),
exclusions (kogo wykluczyć w reklamach), priority 1–3 (1 najważniejszy dla marki).
Nie powtarzaj istniejących segmentów: {existing}.

Dane z Analizy i publikacji:
{_context(session, brand)}"""
    try:
        form, completion = strategist.structured(system_prompt(session, brand, "strategist"), prompt,
                                                 "zapisz_segmenty", "Zapisuje propozycje segmentów odbiorców.", SCHEMA,
                                                 SegmentsForm.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, "strategist", "audience_proposal", error.completion)
        raise
    usage.record(session, brand.id, "strategist", "audience_proposal", completion)
    room = MAX_SEGMENTS - len(segments_of(session, brand.id))
    created = []
    for proposal in form.segments[:max(room, 0)]:
        data = SegmentIn.model_validate(proposal.model_dump())
        if data.age_min and data.age_max and data.age_min > data.age_max:
            data.age_min, data.age_max = data.age_max, data.age_min
        created.append(create(session, brand.id, data, source="agent", status="proposed"))
    return created


def import_csv(session: Session, brand_id: str, content: bytes) -> tuple[int, list[str]]:
    """Segmenty z CSV (kolumny jak w eksporcie; listy rozdzielone średnikiem). Zwraca liczbę dodanych i uwagi."""
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1250", errors="replace")
    header = text.splitlines()[0] if text.strip() else ""
    delimiter = max((";", ",", "\t"), key=header.count)  # Excel w Polsce zapisuje CSV ze średnikiem
    rows = list(csv.DictReader(io.StringIO(text), delimiter=delimiter))
    if not rows or "nazwa" not in {(name or "").strip().lower() for name in rows[0]}:
        raise AudienceError("Plik musi mieć nagłówek z kolumną „nazwa” (najlepiej zacznij od pobranego wzoru).")
    added, notes = 0, []
    for number, row in enumerate(rows, 2):
        values = {CSV_COLUMNS[key.strip().lower()]: value for key, value in row.items()
                  if key and key.strip().lower() in CSV_COLUMNS and value not in (None, "")}
        try:
            create(session, brand_id, SegmentIn.model_validate(values), source="import")
            added += 1
        except (ValueError, AudienceError) as error:
            notes.append(f"Wiersz {number}: {str(error).splitlines()[0][:160]}")
    return added, notes


def export_csv(segments: list[AudienceSegment]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(CSV_COLUMNS)
    for segment in segments:
        writer.writerow([
            "; ".join(getattr(segment, field)) if field in LISTS else (getattr(segment, field) or "")
            for field in CSV_COLUMNS.values()
        ])
    return buffer.getvalue()
