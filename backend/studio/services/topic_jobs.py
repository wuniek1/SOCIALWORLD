"""Przegląd tematów w tle: uruchamiany ręcznie albo raz w tygodniu według ustawień marki.

Przegląd trwa kilka minut, więc działa w osobnym wątku; ekran sprawdza jego stan.
Harmonogram działa, dopóki Studio jest włączone.
"""

from datetime import datetime

from sqlmodel import Session, select

from studio.models import Brand, Topic, TopicRun, now
from studio.services import costs, diagnostics, llm, notifications, topics
from studio.services.ai import AIError
from studio.services.credentials import connected_secret
from studio.services.jobs import STOPPED, JobContext, JobError, aware, due_today, is_stale, launch
from studio.services.openai import OpenAIClient


def running(session: Session, brand_id: str) -> TopicRun | None:
    run = session.exec(select(TopicRun).where(TopicRun.brand_id == brand_id, TopicRun.status == "running")
                       .order_by(TopicRun.started_at.desc())).first()
    if run and is_stale(run.started_at):
        run.status, run.error, run.finished_at = "failed", STOPPED, now()
        session.add(run)
        session.commit()
        return None
    return run


def start(context: JobContext, brand_id: str, trigger: str) -> TopicRun:
    with Session(context.engine) as session:
        problem = llm.missing(session, context.box, brand_id, ["trend_analyst"])
        if problem:
            raise JobError(problem)
        if running(session, brand_id):
            raise JobError("Przegląd tematów już trwa. Poczekaj na wynik.")
        costs.ensure_budget(session, brand_id)
        run = TopicRun(brand_id=brand_id, trigger=trigger)
        session.add(run)
        session.commit()
        session.refresh(run)
    launch(context, execute, run.id)
    return run


def execute(context: JobContext, run_id: int) -> None:
    with Session(context.engine) as session, context.http() as http:
        run = session.get(TopicRun, run_id)
        brand = session.get(Brand, run.brand_id)
        openai_key = connected_secret(session, context.box, "openai")
        try:
            brain, _ = llm.brain_for(session, context.box, http, brand.id, "trend_analyst")
            clerk, _ = llm.brain_for(session, context.box, http, brand.id, "trend_analyst", light=True)
            topics.run(session, brand, run, brain, OpenAIClient(openai_key, http) if openai_key else None, clerk)
            run.status = "done"
        except AIError as error:
            run.status, run.error = "failed", str(error)
            if error.diagnostics:
                diagnostics.save(context.log_dir, "tematy", error.diagnostics)
                run.error += " Szczegóły zapisano w folderze data/logs."
        run.finished_at = now()
        session.add(run)
        link = f"/marka/{brand.id}/tematy"
        if run.status == "done":
            found = len(session.exec(select(Topic.id).where(Topic.run_id == run.id)).all())
            notifications.notify(session, brand.id, "topics", f"Nowe tematy: {brand.name}",
                                 f"Łowca trendów znalazł {found} tematów do oceny.", link)
        else:
            notifications.notify(session, brand.id, "topics", f"Przegląd tematów nieudany: {brand.name}", run.error,
                                 link, "error")
        session.commit()


def due_brands(session: Session, moment: datetime) -> list[str]:
    """Marki, których cotygodniowy przegląd powinien ruszyć teraz (dzień i godzina z ustawień, czas lokalny)."""
    due = []
    for brand in session.exec(select(Brand)).all():
        settings = topics.settings_for(session, brand)
        planned = due_today(settings.time, moment) if settings.weekly and settings.weekday == moment.weekday() else None
        if planned is None or aware(brand.created_at).astimezone() > planned:
            continue
        today = session.exec(select(TopicRun).where(TopicRun.brand_id == brand.id, TopicRun.trigger == "schedule")
                             .order_by(TopicRun.started_at.desc())).first()
        if today is None or aware(today.started_at).astimezone().date() < moment.date():
            due.append(brand.id)
    return due


def check_due(context: JobContext, moment: datetime) -> None:
    with Session(context.engine) as session:
        brand_ids = due_brands(session, moment)
    for brand_id in brand_ids:
        try:
            start(context, brand_id, "schedule")
        except (JobError, costs.BudgetExceeded):
            continue
