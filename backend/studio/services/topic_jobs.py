"""Przegląd tematów w tle: uruchamiany ręcznie albo rano według ustawień marki.

Przegląd trwa kilka minut, więc działa w osobnym wątku; ekran sprawdza jego stan.
Harmonogram działa, dopóki Studio jest włączone.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from studio.models import Brand, TopicRun, now
from studio.services import costs, diagnostics, topics
from studio.services.ai import AIError
from studio.services.claude import ClaudeClient
from studio.services.credentials import connected_secret
from studio.services.openai import OpenAIClient
from studio.services.secrets import SecretBox

STALE_AFTER = timedelta(minutes=20)
CHECK_EVERY_SECONDS = 60


@dataclass
class JobContext:
    engine: Engine
    box: SecretBox
    http: Callable[[], httpx.Client]
    log_dir: Path
    inline: bool = False


class JobError(Exception):
    """Błąd z komunikatem, który można pokazać użytkownikowi."""


def running(session: Session, brand_id: str) -> TopicRun | None:
    run = session.exec(select(TopicRun).where(TopicRun.brand_id == brand_id, TopicRun.status == "running")
                       .order_by(TopicRun.started_at.desc())).first()
    if run and _aware(run.started_at) < now() - STALE_AFTER:
        run.status, run.error, run.finished_at = "failed", "Przegląd przerwano: Studio zostało zamknięte.", now()
        session.add(run)
        session.commit()
        return None
    return run


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=now().tzinfo)


def start(context: JobContext, brand_id: str, trigger: str) -> TopicRun:
    with Session(context.engine) as session:
        if connected_secret(session, context.box, "anthropic") is None:
            raise JobError("Podłącz Claude w Integracjach, żeby Łowca trendów mógł szukać tematów.")
        if running(session, brand_id):
            raise JobError("Przegląd tematów już trwa. Poczekaj na wynik.")
        costs.ensure_budget(session, brand_id)
        run = TopicRun(brand_id=brand_id, trigger=trigger)
        session.add(run)
        session.commit()
        session.refresh(run)
    if context.inline:
        execute(context, run.id)
    else:
        threading.Thread(target=execute, args=(context, run.id), daemon=True).start()
    return run


def execute(context: JobContext, run_id: int) -> None:
    with Session(context.engine) as session, context.http() as http:
        run = session.get(TopicRun, run_id)
        brand = session.get(Brand, run.brand_id)
        claude_key = connected_secret(session, context.box, "anthropic")
        openai_key = connected_secret(session, context.box, "openai")
        try:
            topics.run(session, brand, run, ClaudeClient(claude_key, http),
                       OpenAIClient(openai_key, http) if openai_key else None)
            run.status = "done"
        except AIError as error:
            run.status, run.error = "failed", str(error)
            if error.diagnostics:
                diagnostics.save(context.log_dir, "tematy", error.diagnostics)
                run.error += " Szczegóły zapisano w folderze data/logs."
        run.finished_at = now()
        session.add(run)
        session.commit()


def due_brands(session: Session, moment: datetime) -> list[str]:
    """Marki, których poranny przegląd powinien ruszyć teraz (czas lokalny komputera)."""
    due = []
    for brand in session.exec(select(Brand)).all():
        settings = topics.settings_for(session, brand)
        if not settings.daily or moment.strftime("%H:%M") < settings.daily_time:
            continue
        hour, minute = map(int, settings.daily_time.split(":"))
        if _aware(brand.created_at).astimezone() > moment.replace(hour=hour, minute=minute, second=0, microsecond=0):
            continue
        today = session.exec(select(TopicRun).where(TopicRun.brand_id == brand.id, TopicRun.trigger == "schedule")
                             .order_by(TopicRun.started_at.desc())).first()
        if today is None or _aware(today.started_at).astimezone().date() < moment.date():
            due.append(brand.id)
    return due


def start_scheduler(context: JobContext) -> threading.Thread:
    def loop():
        while True:
            with Session(context.engine) as session:
                brand_ids = due_brands(session, datetime.now().astimezone())
            for brand_id in brand_ids:
                try:
                    start(context, brand_id, "schedule")
                except (JobError, costs.BudgetExceeded):
                    continue
            time.sleep(CHECK_EVERY_SECONDS)

    thread = threading.Thread(target=loop, daemon=True, name="topics-scheduler")
    thread.start()
    return thread
