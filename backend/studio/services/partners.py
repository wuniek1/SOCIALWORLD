"""Partnerzy i twórcy: lejek współprac, ocena dopasowania do marki i segmentów, import i eksport CSV."""

import csv
import io
from datetime import date

from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session, col, select

from studio.catalog.process import PLATFORMS
from studio.models import Brand, CompetitorCandidate, Partner
from studio.services import audiences, costs, usage
from studio.services.ai import StructuredError, Tolerant, rating, tool_schema
from studio.services.llm import Brain
from studio.services.prompts import system_prompt

KINDS = {"creator": "Twórca", "brand": "Marka", "media": "Media"}
STAGES = {"idea": "Pomysł", "contacted": "Kontakt", "talks": "Rozmowy", "active": "Współpraca", "done": "Zakończona",
          "rejected": "Odrzucona"}
PLATFORM_KEYS = {option.key for option in PLATFORMS}
CSV_COLUMNS = {"nazwa": "name", "rodzaj": "kind", "serwis": "platform", "profil": "url", "obserwujacy": "followers",
               "nisza": "niche", "email": "email", "etap": "stage", "notatki": "notes"}
STAGE_BY_LABEL = {label.lower(): key for key, label in STAGES.items()}
KIND_BY_LABEL = {label.lower(): key for key, label in KINDS.items()}


class PartnerError(ValueError):
    """Komunikat dla użytkownika."""


class PartnerIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    kind: str = "creator"
    platform: str = ""
    url: str = Field(default="", max_length=300)
    followers: int | None = Field(default=None, ge=0)
    niche: str = Field(default="", max_length=200)
    email: str = Field(default="", max_length=200, pattern=r"^$|^[^@\s]+@[^@\s]+\.[^@\s]+$")
    stage: str = "idea"
    segment_ids: list[int] = Field(default_factory=list)
    notes: str = Field(default="", max_length=2000)
    last_contact: date | None = None

    @field_validator("kind", mode="before")
    @classmethod
    def _kind(cls, value) -> str:
        text = str(value or "creator").strip().lower()
        text = KIND_BY_LABEL.get(text, text)
        if text not in KINDS:
            raise ValueError("rodzaj: twórca, marka albo media")
        return text

    @field_validator("stage", mode="before")
    @classmethod
    def _stage(cls, value) -> str:
        text = str(value or "idea").strip().lower()
        text = STAGE_BY_LABEL.get(text, text)
        if text not in STAGES:
            raise ValueError("nieznany etap współpracy")
        return text

    @field_validator("platform", mode="before")
    @classmethod
    def _platform(cls, value) -> str:
        text = str(value or "").strip().lower()
        return text if text in PLATFORM_KEYS else ""

    @field_validator("followers", mode="before")
    @classmethod
    def _followers(cls, value):
        digits = "".join(ch for ch in str(value or "") if ch.isdigit())
        return int(digits) if digits else None

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, value) -> str:
        return str(value or "").strip()


def partners_of(session: Session, brand_id: str) -> list[Partner]:
    return list(session.exec(select(Partner).where(Partner.brand_id == brand_id)
                             .order_by(col(Partner.fit_score).desc(), col(Partner.id))).all())


def _valid_segments(session: Session, brand_id: str, ids: list[int]) -> list[int]:
    known = {segment.id for segment in audiences.segments_of(session, brand_id)}
    return [segment_id for segment_id in ids if segment_id in known]


def save(session: Session, brand_id: str, data: PartnerIn, partner: Partner | None = None) -> Partner:
    partner = partner or Partner(brand_id=brand_id, name=data.name)
    for field, value in data.model_dump().items():
        setattr(partner, field, value)
    partner.segment_ids = _valid_segments(session, brand_id, data.segment_ids)
    session.add(partner)
    session.commit()
    session.refresh(partner)
    return partner


def from_candidates(session: Session, brand_id: str, candidate_ids: list[int]) -> int:
    """Konta z wyszukiwania konkurencji jako kandydaci do współpracy (bez duplikatów po adresie)."""
    known = {partner.url for partner in partners_of(session, brand_id) if partner.url}
    added = 0
    for candidate_id in candidate_ids:
        candidate = session.get(CompetitorCandidate, candidate_id)
        if candidate is None or candidate.brand_id != brand_id or (candidate.url and candidate.url in known):
            continue
        session.add(Partner(brand_id=brand_id, name=candidate.title or candidate.handle, platform=candidate.platform,
                            url=candidate.url, thumbnail_url=candidate.thumbnail_url, followers=candidate.followers,
                            niche=", ".join(candidate.content_types), notes=candidate.reason))
        known.add(candidate.url)
        added += 1
    session.commit()
    return added


class FitForm(Tolerant):
    score: int = Field(ge=0, le=100)
    reason: str = Field(min_length=3, max_length=600)
    segment_ids: list[int] = Field(default_factory=list)
    ideas: list[str] = Field(default_factory=list, max_length=4)

    @field_validator("score", mode="before")
    @classmethod
    def _score(cls, value) -> int:
        return rating(value)

    @field_validator("segment_ids", mode="before")
    @classmethod
    def _ids(cls, value) -> list[int]:
        items = value if isinstance(value, list) else [value]
        return [int(item) for item in items if str(item).strip().isdigit()]

    @field_validator("ideas", mode="before")
    @classmethod
    def _ideas(cls, value) -> list[str]:
        items = value if isinstance(value, list) else [value]
        return [str(item).strip()[:200] for item in items if str(item).strip()][:4]


FIT_SCHEMA = tool_schema(FitForm)


def assess(session: Session, brand: Brand, partner: Partner, strategist: Brain) -> None:
    """Strateg ocenia dopasowanie partnera do marki i jej segmentów (0–100) i proponuje formy współpracy."""
    costs.ensure_budget(session, brand.id)
    segments = audiences.segments_of(session, brand.id, include_proposed=False)
    listing = "\n\n".join(f"id {s.id}: {audiences.describe(s)}" for s in segments) or "brak segmentów"
    prompt = f"""Oceń dopasowanie partnera do marki „{brand.name}” (0–100) do współpracy przy treściach i kampaniach.
Partner: {partner.name} ({KINDS[partner.kind]}), serwis {partner.platform or 'nieznany'}, {partner.url or 'bez adresu'},
obserwujący: {partner.followers if partner.followers is not None else 'nieznani'}, nisza: {partner.niche or 'brak'}.
Notatki: {partner.notes or 'brak'}.
Oceń: zgodność wartości i tonu z Brand DNA, pokrycie z segmentami odbiorców, wiarygodność i ryzyka wizerunkowe
(oceniaj tylko na podstawie podanych informacji; nie zgaduj faktów o osobie). Skala: 85+ wspólni odbiorcy i wartości,
60–84 pasuje z jednym wyraźnym zastrzeżeniem, 40–59 słaby związek, poniżej 40 ryzyko albo brak związku. Gdy danych jest
mało, nie dawaj więcej niż 60 i napisz, czego brakuje.
reason: 2–3 zdania po polsku: najmocniejszy argument za i najsłabsza strona. segment_ids: id segmentów, do których partner najlepiej trafia.
ideas: 2–4 konkretne formy współpracy (np. wspólna rolka, recenzja, live), każda z tematem, który
łączy partnera i markę.

Segmenty marki:
{listing}"""
    try:
        form, completion = strategist.structured(system_prompt(session, brand, "strategist"), prompt,
                                                 "zapisz_dopasowanie", "Zapisuje ocenę dopasowania partnera.",
                                                 FIT_SCHEMA, FitForm.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, "strategist", "partner_fit", error.completion)
        raise
    usage.record(session, brand.id, "strategist", "partner_fit", completion)
    partner.fit_score, partner.fit_reason, partner.ideas = form.score, form.reason, form.ideas
    partner.segment_ids = _valid_segments(session, brand.id, form.segment_ids) or partner.segment_ids
    session.add(partner)
    session.commit()


def import_csv(session: Session, brand_id: str, content: bytes) -> tuple[int, list[str]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1250", errors="replace")
    header = text.splitlines()[0] if text.strip() else ""
    delimiter = max((";", ",", "\t"), key=header.count)
    rows = list(csv.DictReader(io.StringIO(text), delimiter=delimiter))
    if not rows or "nazwa" not in {(name or "").strip().lower() for name in rows[0]}:
        raise PartnerError("Plik musi mieć nagłówek z kolumną „nazwa” (najlepiej zacznij od pobranego eksportu).")
    added, notes = 0, []
    for number, row in enumerate(rows, 2):
        values = {CSV_COLUMNS[key.strip().lower()]: value for key, value in row.items()
                  if key and key.strip().lower() in CSV_COLUMNS and value not in (None, "")}
        try:
            save(session, brand_id, PartnerIn.model_validate(values))
            added += 1
        except ValueError as error:
            notes.append(f"Wiersz {number}: {str(error).splitlines()[0][:160]}")
    return added, notes


def export_csv(partners: list[Partner]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(CSV_COLUMNS)
    for partner in partners:
        writer.writerow([KINDS[partner.kind] if field == "kind" else STAGES[partner.stage] if field == "stage"
                         else getattr(partner, field) if getattr(partner, field) is not None else ""
                         for field in CSV_COLUMNS.values()])
    return buffer.getvalue()
