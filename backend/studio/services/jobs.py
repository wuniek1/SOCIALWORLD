"""Zadania w tle: osobny wątek dla długiej pracy i harmonogram, który działa, dopóki Studio jest włączone."""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from sqlalchemy.engine import Engine

from studio.models import now
from studio.services import diagnostics
from studio.services.secrets import SecretBox

STARTED_AT = now()  # zadania zaczęte wcześniej przerwało zamknięcie Studia
STALE_AFTER = timedelta(minutes=20)
JOB_THREAD = "zadanie"
CHECK_EVERY_SECONDS = 60
STOPPED = "Przerwano: Studio zostało zamknięte w trakcie pracy."


@dataclass
class JobContext:
    engine: Engine
    box: SecretBox
    http: Callable[[], httpx.Client]
    data_dir: Path
    inline: bool = False

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"


class JobError(Exception):
    """Błąd z komunikatem, który można pokazać użytkownikowi."""


def aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=now().tzinfo)


def is_stale(started_at: datetime) -> bool:
    return aware(started_at) < max(STARTED_AT, now() - STALE_AFTER)


def launch(context: JobContext, target: Callable, *args) -> None:
    """W testach od razu, w aplikacji w osobnym wątku."""
    if context.inline:
        target(context, *args)
    else:
        threading.Thread(target=target, args=(context, *args), daemon=True, name=JOB_THREAD).start()


def running() -> list[threading.Thread]:
    """Zadania w toku, bez samego harmonogramu."""
    return [thread for thread in threading.enumerate() if thread.name == JOB_THREAD]


def due_today(time_text: str, moment: datetime) -> datetime | None:
    """Dzisiejsza pora z ustawień (HH:MM, czas lokalny), jeśli już minęła."""
    hour, minute = map(int, time_text.split(":"))
    planned = moment.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return planned if moment >= planned else None


Check = Callable[[JobContext, datetime], None]


def run_checks(context: JobContext, checks: list[Check], moment: datetime) -> None:
    """Jedno przejście harmonogramu. Błąd jednego zadania trafia do logu i nie zatrzymuje pozostałych."""
    for check in checks:
        try:
            check(context, moment)
        except Exception as error:  # noqa: BLE001
            diagnostics.save(context.log_dir, "harmonogram", f"{check.__module__}.{check.__name__}: {error!r}")


def start_scheduler(context: JobContext, checks: list[Check]) -> threading.Thread:
    def loop():
        while True:
            run_checks(context, checks, datetime.now().astimezone())
            time.sleep(CHECK_EVERY_SECONDS)

    thread = threading.Thread(target=loop, daemon=True, name="scheduler")
    thread.start()
    return thread
