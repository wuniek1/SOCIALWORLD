"""Wnioski z wyników: raz w tygodniu Analityk wyników czyta, co zadziałało, i proponuje wnioski do pamięci marki.

Do agentów trafiają dopiero wnioski zatwierdzone przez właściciela. O ich sile decyduje kod: liczy dojrzałe publikacje,
które wniosek popierają, i odejmuje te, które mu przeczą. Harmonogram nadrabia przerwę, gdy Studio było wyłączone.
"""

from datetime import datetime, timedelta

from pydantic import Field
from sqlmodel import Session, col, select

from studio.models import Brand, ChangeLog, MemoryEntry
from studio.services import costs, diagnostics, llm, notifications, results, topics, usage
from studio.services.ai import AIError, StructuredError, Tolerant, tool_schema
from studio.services.jobs import JobContext, aware, launch
from studio.services.llm import Brain
from studio.services.prompts import system_prompt

EVERY = timedelta(days=7)
AT_LEAST = 2
ANALYST = "performance_analyst"
LINK = "/marka/{}/publikacja?widok=wyniki"


class LessonsError(ValueError):
    """Komunikat dla użytkownika."""


class Lesson(Tolerant):
    text: str = Field(min_length=10, max_length=300)
    supports: list[int] = Field(min_length=1, max_length=30)
    against: list[int] = Field(default_factory=list, max_length=30)
    replaces: int | None = None


class LessonsForm(Tolerant):
    insights: list[Lesson] = Field(default_factory=list, max_length=6)


SCHEMA = tool_schema(LessonsForm)


def _entries(session: Session, brand_id: str, status: str) -> list[MemoryEntry]:
    return list(session.exec(select(MemoryEntry).where(
        MemoryEntry.brand_id == brand_id, MemoryEntry.kind == "insight", MemoryEntry.status == status)
        .order_by(col(MemoryEntry.id))).all())


def proposals(session: Session, brand_id: str) -> list[MemoryEntry]:
    return _entries(session, brand_id, "proposed")


def _prompt(rows: list[dict], accepted: list[MemoryEntry], rejected: list[MemoryEntry]) -> str:
    def describe(number: int, row: dict) -> str:
        idea = row["direction"]
        lines = [f"{number}. „{row['title']}” ({row['format']}, {row['place']}, {row['published_at']:%d.%m.%Y})",
                 f"   hak: „{row['hook']}”; wyniki: {row['metrics']}; względem zwykłego posta: {row['ratio'] or 'brak'}"]
        if idea:
            lines.append(f"   dla kogo: {idea['person']}; uczucie: od „{idea['feeling_from']}” do „{idea['feeling_to']}”; "
                         f"obraz: {idea['look']}")
        if not row["ripe"]:
            lines.append("   świeża publikacja, jeszcze zbiera wyniki: nie opieraj na niej wniosku")
        return "\n".join(lines)

    known = "\n".join(f"{number}. {entry.text}" for number, entry in enumerate(accepted, 1)) or "brak"
    listing = "\n".join(describe(number, row) for number, row in enumerate(rows, 1))
    refused = "".join(f"\n- {entry.text}" for entry in rejected[-10:])
    return f"""Przeczytaj wyniki opublikowanych materiałów marki i zaproponuj najwyżej 5 wniosków dla Załogi.

Publikacje:
{listing}

Wnioski, które marka już przyjęła:
{known}
{f"Wnioski, które właściciel odrzucił (nie proponuj ich ponownie):{refused}" if refused else ""}

Dobry wniosek:
- jest jednym zdaniem po polsku: co powtórzyć albo czego unikać, z liczbą i z ruchem na następny materiał;
- mówi o mechanizmie (hak, uczucie, obraz, format, serwis), a nie o samym temacie;
- powstaje z porównania materiałów, które różnią się możliwie jedną rzeczą;
- wymienia w supports numery wszystkich publikacji, które go potwierdzają, a w against tych, które mu przeczą.
Sprawdź też przyjęte wnioski. Gdy nowe wyniki przeczą któremuś albo go uściślają, podaj jego numer w replaces.
Nie powtarzaj przyjętych wniosków. Gdy wyniki niczego nie rozstrzygają, zwróć mniej wniosków albo pustą listę."""


def propose(session: Session, brand: Brand, analyst: Brain) -> list[MemoryEntry]:
    """Nowe propozycje zastępują te, na które nikt jeszcze nie odpowiedział: powstają z tych samych, pełniejszych danych."""
    rows = results.measured(session, brand.id)
    if len(rows) < AT_LEAST:
        raise LessonsError("Wnioski mają sens od 2 opublikowanych materiałów z wynikami.")
    costs.ensure_budget(session, brand.id)
    accepted = _entries(session, brand.id, "active")
    prompt = _prompt(rows, accepted, _entries(session, brand.id, "rejected"))
    try:
        form, completion = analyst.structured(system_prompt(session, brand, ANALYST), prompt, "zapisz_wnioski",
                                              "Zapisuje wnioski z wyników publikacji.", SCHEMA, LessonsForm.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, ANALYST, "publishing_insights", error.completion)
        raise
    usage.record(session, brand.id, ANALYST, "publishing_insights", completion)

    for entry in proposals(session, brand.id):
        session.delete(entry)
    telling = {number for number, row in enumerate(rows, 1) if row["ripe"] and row["ratio"] is not None}
    for lesson in form.insights:
        against = set(lesson.against) & telling
        evidence = len((set(lesson.supports) & telling) - against) - len(against)
        outdated = accepted[lesson.replaces - 1].id if lesson.replaces in range(1, len(accepted) + 1) else None
        session.add(MemoryEntry(brand_id=brand.id, kind="insight", text=lesson.text, source="results", status="proposed",
                                evidence=max(evidence, 0), replaces=outdated))
    session.commit()
    return proposals(session, brand.id)


# --- co tydzień ---------------------------------------------------------------------------------------------


def _is_due(session: Session, brand: Brand, moment: datetime) -> bool:
    """Minął tydzień od ostatniego przeglądu i od tego czasu dojrzały wyniki kolejnej publikacji."""
    if not topics.settings_for(session, brand).weekly:
        return False
    last = session.exec(select(ChangeLog.created_at).where(ChangeLog.brand_id == brand.id, ChangeLog.area == "lessons")
                        .order_by(col(ChangeLog.created_at).desc())).first()
    if last and moment - aware(last) < EVERY:
        return False
    ripe = [row for row in results.measured(session, brand.id) if row["ripe"]]
    return len(ripe) >= AT_LEAST and (last is None or any(results.ripe_at(row) > aware(last) for row in ripe))


def check_due(context: JobContext, moment: datetime) -> None:
    with Session(context.engine) as session:
        due = [brand.id for brand in session.exec(select(Brand)).all() if _is_due(session, brand, moment)
               and llm.missing(session, context.box, brand.id, [ANALYST]) is None]
        for brand_id in due:  # zapis od razu, żeby kolejne sprawdzenie nie uruchomiło tego drugi raz
            session.add(ChangeLog(brand_id=brand_id, area="lessons", summary="Cotygodniowe wnioski z wyników"))
        session.commit()
    for brand_id in due:
        launch(context, run, brand_id)


def run(context: JobContext, brand_id: str) -> None:
    with Session(context.engine) as session, context.http() as http:
        brand = session.get(Brand, brand_id)
        link = LINK.format(brand_id)
        try:
            analyst, _ = llm.brain_for(session, context.box, http, brand_id, ANALYST)
            found = propose(session, brand, analyst)
        except (AIError, costs.BudgetExceeded) as error:
            if isinstance(error, AIError):
                diagnostics.save(context.log_dir, "wnioski", error.diagnostics)
            notifications.notify(session, brand_id, "lessons", f"Wnioski nie powstały: {brand.name}", str(error), link, "error")
        else:
            if found:
                notifications.notify(session, brand_id, "lessons", f"Wnioski z wyników: {brand.name}",
                                     f"Do decyzji: {len(found)}. Zatwierdzone poprowadzą następne materiały.", link)
        session.commit()
