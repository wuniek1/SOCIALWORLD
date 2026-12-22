"""Ster: polecenie dla Załogi w zwykłych słowach („zrób rolkę o pierwszym rowerze córki na piątek”).

Producent (tańszy model) zamienia polecenie na plan projektu: tytuł, brief, format, serwis, segment i termin.
Plan niczego nie zleca – projekt powstaje dopiero po zatwierdzeniu, zwykłą ścieżką Produkcji."""

from datetime import datetime

from pydantic import Field
from sqlmodel import Session, select

from studio.catalog.process import FORMATS, PLATFORM_NAMES
from studio.models import Brand, Report
from studio.services import costs, usage
from studio.services.ai import StructuredError, Tolerant, tool_schema
from studio.services.audiences import segments_of
from studio.services.llm import Brain
from studio.services.production import VIDEO, author_for, checkers
from studio.services.prompts import agent_of, member_of, system_prompt

WEEKDAYS = ("poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela")
FORMAT_NAMES = {option.key: option.name for option in FORMATS}


class PlanForm(Tolerant):
    title: str = Field(min_length=3, max_length=120)
    brief: str = Field(default="", max_length=900)
    format: str = ""
    platform: str = ""
    segment: str = Field(default="", max_length=80)
    publish_at: str = Field(default="", max_length=16)


SCHEMA = tool_schema(PlanForm)


def _publish_at(text: str, moment: datetime) -> datetime | None:
    try:
        when = datetime.fromisoformat(text).replace(tzinfo=moment.tzinfo)
    except ValueError:
        return None
    return when if when > moment else None


def _last_report(session: Session, brand: Brand) -> str:
    """Skrót ostatniego raportu, żeby polecenie mogło się do niego odwołać („karuzela z ostatniego raportu”)."""
    report = session.exec(select(Report).where(Report.brand_id == brand.id, Report.status == "done")
                          .order_by(Report.created_at.desc())).first()
    if not report:
        return "brak"
    content = report.content
    findings = "; ".join(f"{item['title']}: {item['detail']}" for item in content.get("findings", [])[:4])
    return f"{report.title}. {content.get('summary', '')} Wnioski: {findings or 'brak'}"


def steps(session: Session, brand: Brand, format_key: str, publish_at: datetime | None) -> list[dict]:
    """Kolejne kroki Załogi dla planu – te same, które Produkcja wykona po zleceniu."""
    author_key = author_for(session, brand.id, format_key)
    author = agent_of(member_of(session, brand.id, author_key), author_key).name
    *others, last = checkers(session, brand.id).values()
    checks = f"{', '.join(others)} i {last}"
    media = ("Wideo: plan ujęć, kadry w stylu marki, klipy, lektor, muzyka i montaż – z wyceną przed zleceniem"
             if format_key in VIDEO else "Grafiki w stylu marki – z kosztem przed zleceniem")
    when = (f"{WEEKDAYS[publish_at.weekday()]} {publish_at:%d.%m, %H:%M}" if publish_at
            else "termin wybierzesz w High Tide")
    return [
        {"agent": author, "task": "Pisze szkic: hak, scenariusz albo slajdy, opis i CTA"},
        {"agent": checks, "task": "Sprawdzają zgodność z marką, fakty i wymogi formatu"},
        {"agent": "Ty", "task": "Akceptujesz szkic albo prosisz o poprawkę"},
        {"agent": "Wave Studio", "task": media},
        {"agent": "High Tide", "task": f"Publikacja: {when}"},
    ]


def plan(session: Session, brand: Brand, text: str, producer: Brain, moment: datetime) -> dict:
    costs.ensure_budget(session, brand.id)
    segments = segments_of(session, brand.id, include_proposed=False)
    formats = ", ".join(f"{key} ({FORMAT_NAMES[key]})" for key in brand.formats)
    platforms = ", ".join(f"{key} ({PLATFORM_NAMES[key]})" for key in brand.platforms)
    prompt = f"""Zamień polecenie właściciela marki na plan jednego materiału dla zespołu.
Dziś jest {WEEKDAYS[moment.weekday()]}, {moment:%Y-%m-%d %H:%M}.

Polecenie: „{text}”
Ostatni raport marki (tylko gdy polecenie mówi o raporcie): {_last_report(session, brand)}

Wypełnij: title (roboczy tytuł materiału), brief (2–4 zdania dla autora: jedna teza materiału, dla
kogo i w jakiej sytuacji, co odbiorca ma zrobić po obejrzeniu, co konkretnie pokazać),
format (jeden klucz z: {formats}), platform (jeden klucz z: {platforms}),
segment (nazwa jednego z segmentów: {", ".join(s.name for s in segments) or "brak – zostaw puste"}),
publish_at (termin publikacji RRRR-MM-DDTGG:MM, jeśli polecenie go podaje lub sugeruje dzień; bez godziny przyjmij 18:00;
bez terminu zostaw puste). Nie wymyślaj faktów, których nie ma w poleceniu, raporcie ani w Brand DNA."""
    try:
        form, completion = producer.structured(system_prompt(session, brand, "producer"), prompt, "zapisz_plan",
                                               "Zapisuje plan materiału dla zespołu.", SCHEMA,
                                               PlanForm.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, "producer", "ster_plan", error.completion)
        raise
    usage.record(session, brand.id, "producer", "ster_plan", completion)

    format_key = form.format if form.format in brand.formats else brand.formats[0]
    platform = form.platform if form.platform in brand.platforms else brand.platforms[0]
    segment = next((s for s in segments if s.name.casefold() == form.segment.strip().casefold()), None)
    publish_at = _publish_at(form.publish_at, moment)
    brief = form.brief.strip()
    if publish_at:
        brief = f"{brief}\n\nPlanowana publikacja: {WEEKDAYS[publish_at.weekday()]} {publish_at:%d.%m.%Y, %H:%M}.".strip()
    return {
        "command": text,
        "title": form.title.strip(),
        "brief": brief,
        "format": format_key,
        "platform": platform,
        "segment_id": segment.id if segment else None,
        "segment": segment.name if segment else "",
        "publish_at": publish_at.isoformat() if publish_at else None,
        "steps": steps(session, brand, format_key, publish_at),
    }
