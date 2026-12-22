"""Samoczynne odświeżanie danych kont marki (własnych i konkurencji) według ustawień marki."""

from datetime import datetime

from sqlmodel import Session, select

from studio.models import Brand, RefreshSettings, now
from studio.services import channels, costs, notifications
from studio.services.jobs import JobContext, aware, due_today, launch

MAX_DAYS = 2  # dane konkurencji zmieniają się wolno: częstsze odświeżanie to głównie koszt Apify


def settings_for(session: Session, brand_id: str) -> RefreshSettings:
    return session.get(RefreshSettings, brand_id) or RefreshSettings(brand_id=brand_id)


def due_brands(session: Session, moment: datetime) -> list[str]:
    due = []
    for settings in session.exec(select(RefreshSettings)).all():
        if moment.weekday() not in (settings.days or []) or due_today(settings.time, moment) is None:
            continue
        if not channels.channels_of(session, settings.brand_id):
            continue
        last = aware(settings.last_run_at).astimezone().date() if settings.last_run_at else None
        if last is None or last < moment.date():
            due.append(settings.brand_id)
    return due


def check_due(context: JobContext, moment: datetime) -> None:
    with Session(context.engine) as session:
        brand_ids = due_brands(session, moment)
        for brand_id in brand_ids:  # zapis od razu, żeby kolejne sprawdzenie nie uruchomiło tego drugi raz
            settings = settings_for(session, brand_id)
            settings.last_run_at, settings.last_result = now(), "Odświeżanie trwa…"
            session.add(settings)
        session.commit()
    for brand_id in brand_ids:
        launch(context, run, brand_id)


def run(context: JobContext, brand_id: str) -> None:
    link = f"/marka/{brand_id}/analiza?widok=obserwowane"
    with Session(context.engine) as session, context.http() as http:
        brand = session.get(Brand, brand_id)
        accounts = channels.channels_of(session, brand_id)
        settings = settings_for(session, brand_id)
        try:
            notes = channels.sync_with_sources(session, context.box, http, context.data_dir, brand_id, accounts)
        except costs.BudgetExceeded as error:
            settings.last_result = str(error)
            notifications.notify(session, brand_id, "refresh", "Dane kont nieodświeżone", str(error), link, "error")
        else:
            competitors = sum(1 for account in accounts if account.role == "competitor")
            failed = sum(1 for account in accounts if account.error)
            summary = f"Odświeżono {len(accounts) - failed} z {len(accounts)} kont, w tym {competitors} konkurencji."
            settings.last_result = " ".join([summary, *notes])
            notifications.notify(session, brand_id, "refresh", f"Nowe dane kont: {brand.name}", settings.last_result,
                                 link, "error" if failed or notes else "ok")
        settings.last_run_at = now()
        session.add(settings)
        session.commit()
