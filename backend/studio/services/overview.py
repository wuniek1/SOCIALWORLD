"""Przypływ: stan fali (5 modułów), praca w tle, decyzje, błędy i kalendarz tygodnia marki.

Każdy moduł ma jeden stan, od najważniejszego: błąd, czeka na Ciebie, w toku, gotowe, puste.
Kilka modułów może pracować naraz – każdy liczy swoje zadania osobno."""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta

from sqlmodel import Session, col, select

from studio.catalog.process import STEPS
from studio.models import (
    Brand,
    Channel,
    MemoryEntry,
    ProductionImage,
    ProductionItem,
    ProductionVideo,
    Publication,
    RefreshSettings,
    Report,
    Topic,
    TopicRun,
    TopicSettings,
    VisualReview,
)
from studio.services import results
from studio.services.jobs import aware
from studio.services.progress import brand_progress
from studio.services.publishing import IN_DELIVERY
from studio.services.results import place

PATHS = {"brand": "marka", "analysis": "analiza", "topics": "tematy", "production": "produkcja",
         "publishing": "publikacja"}


@dataclass
class Entry:
    module: str
    title: str
    detail: str = ""
    link: str = ""
    at: datetime | None = None
    count: int = 1  # ile spraw kryje się pod wpisem, np. liczba nowych tematów


@dataclass
class Event:
    kind: str  # publish | production | auto | decision
    title: str
    start: datetime
    minutes: int = 60
    detail: str = ""
    link: str = ""
    publication: int | None = None  # zaplanowaną publikację można przeciągnąć na inny termin


@dataclass
class Board:
    running: list[Entry] = field(default_factory=list)
    waiting: list[Entry] = field(default_factory=list)
    errors: list[Entry] = field(default_factory=list)


def _link(brand: Brand, module: str, query: str = "") -> str:
    return f"/marka/{brand.id}/{PATHS[module]}{query}"


def _project(brand: Brand, item_id: int) -> str:
    return _link(brand, "production", f"?widok=projekty&projekt={item_id}")


def _running(session: Session, brand: Brand, board: Board) -> None:
    if session.exec(select(Report.id).where(Report.brand_id == brand.id, Report.status == "running")).first():
        board.running.append(Entry("analysis", "Łowca trendów pisze raport", link=_link(brand, "analysis", "?widok=raporty")))
    run = session.exec(select(TopicRun).where(TopicRun.brand_id == brand.id, TopicRun.status == "running")).first()
    if run:
        board.running.append(Entry("topics", "Przegląd tematów", "Szukam i weryfikuję tematy", _link(brand, "topics"),
                                   run.started_at))
    items = session.exec(select(ProductionItem).where(ProductionItem.brand_id == brand.id)).all()
    by_id = {item.id: item for item in items}
    for item in items:
        if item.status == "generating":
            board.running.append(Entry("production", item.title, "Autor pisze szkic", _project(brand, item.id),
                                       item.updated_at))
    if not by_id:
        return
    images = session.exec(select(ProductionImage).where(ProductionImage.item_id.in_(by_id))).all()
    for item_id in sorted({i.item_id for i in images if "generating" in (i.status, i.motion_status)}):
        group = [i for i in images if i.item_id == item_id]
        ready = sum(1 for i in group if i.status == "done")
        board.running.append(Entry("production", by_id[item_id].title, f"Grafiki {ready} z {len(group)}",
                                   _project(brand, item_id)))
    for video in session.exec(select(ProductionVideo).where(ProductionVideo.item_id.in_(by_id),
                                                            ProductionVideo.status == "generating")).all():
        board.running.append(Entry("production", by_id[video.item_id].title, video.stage or "Wideo",
                                   _project(brand, video.item_id), video.updated_at))
    for review in session.exec(select(VisualReview).where(VisualReview.item_id.in_(by_id),
                                                          VisualReview.status == "generating")).all():
        board.running.append(Entry("production", by_id[review.item_id].title, "Ocena wizualna",
                                   _project(brand, review.item_id), review.updated_at))


def _waiting(session: Session, brand: Brand, board: Board, moment: datetime) -> None:
    run = session.exec(select(TopicRun).where(TopicRun.brand_id == brand.id)
                       .order_by(TopicRun.started_at.desc())).first()
    if run and run.status == "done":
        topics = session.exec(select(Topic).where(Topic.run_id == run.id)).all()
        if topics and not any(t.status != "new" for t in topics):
            best = max(topics, key=lambda t: t.score)
            board.waiting.append(Entry("topics", "Wybierz temat",
                                       f"{len(topics)} nowych · najmocniejszy: {best.title} ({best.score}/100)",
                                       _link(brand, "topics"), run.finished_at, len(topics)))
    for item in session.exec(select(ProductionItem).where(ProductionItem.brand_id == brand.id,
                                                          ProductionItem.status == "to_approve")).all():
        board.waiting.append(Entry("production", f"Akceptuj: {item.title}", "Szkic przeszedł kontrolę",
                                   _project(brand, item.id), item.updated_at))
    for publication, title in session.exec(
        select(Publication, ProductionItem.title).join(ProductionItem, ProductionItem.id == Publication.item_id)
        .where(Publication.brand_id == brand.id, Publication.status == "planned",
               col(Publication.delivery).not_in(IN_DELIVERY))
    ).all():
        if aware(publication.scheduled_at) <= moment:
            board.waiting.append(Entry("publishing", f"Opublikuj: {title}", "Termin minął – oznacz publikację",
                                       _link(brand, "publishing"), publication.scheduled_at))
    link = _link(brand, "publishing", "?widok=wyniki")
    lessons = session.exec(select(MemoryEntry).where(MemoryEntry.brand_id == brand.id,
                                                     MemoryEntry.status == "proposed")).all()
    if lessons:
        board.waiting.append(Entry("publishing", f"Przejrzyj wnioski z wyników: {len(lessons)}",
                                   "Zatwierdzone poprowadzą następne materiały", link, count=len(lessons)))
    if missing := results.missing(session, brand.id, moment):
        board.waiting.append(Entry("publishing", f"Uzupełnij wyniki publikacji: {missing}",
                                   "Bez nich Studio nie nauczy się, co działa", link, count=missing))


def _channel_errors(session: Session, brand: Brand, board: Board) -> None:
    """Własne konta osobno, a obserwowane (może ich być tysiąc) jednym wpisem z listą do przejrzenia."""
    broken = session.exec(select(Channel).where(Channel.brand_id == brand.id, Channel.error != "")).all()
    watched = [channel for channel in broken if channel.role == "competitor"]
    link = _link(brand, "analysis", "?widok=obserwowane&bledy=1")
    if len(watched) > 1:
        board.errors.append(Entry("analysis", f"Konta bez nowych danych: {len(watched)}",
                                  "Sprawdź adresy albo usuń konta z listy", link, count=len(watched)))
    for channel in broken:
        if channel.role == "own":
            board.errors.append(Entry("analysis", f"Moje konto {channel.handle or channel.title}", channel.error,
                                      f"/marka/{brand.id}/konta"))
        elif len(watched) == 1:
            board.errors.append(Entry("analysis", f"Konto {channel.handle or channel.title}", channel.error, link))


def _errors(session: Session, brand: Brand, board: Board) -> None:
    _channel_errors(session, brand, board)
    run = session.exec(select(TopicRun).where(TopicRun.brand_id == brand.id)
                       .order_by(TopicRun.started_at.desc())).first()
    if run and run.status == "failed":
        board.errors.append(Entry("topics", "Przegląd tematów nie wyszedł", run.error, _link(brand, "topics")))
    for item in session.exec(select(ProductionItem).where(ProductionItem.brand_id == brand.id,
                                                          ProductionItem.status == "failed")).all():
        board.errors.append(Entry("production", item.title, item.error, _project(brand, item.id), item.updated_at))
    items = session.exec(select(ProductionItem.id, ProductionItem.title)
                         .where(ProductionItem.brand_id == brand.id)).all()
    titles = dict(items)
    if titles:
        for video in session.exec(select(ProductionVideo).where(ProductionVideo.item_id.in_(titles),
                                                                ProductionVideo.status == "failed")).all():
            board.errors.append(Entry("production", f"Wideo: {titles[video.item_id]}", video.error,
                                      _project(brand, video.item_id), video.updated_at))
    for publication in session.exec(select(Publication).where(Publication.brand_id == brand.id,
                                                              Publication.delivery == "failed")).all():
        board.errors.append(Entry("publishing", f"Nie opublikowano: {titles[publication.item_id]}",
                                  publication.delivery_error, _link(brand, "publishing"), publication.sent_at))


def _calendar(session: Session, brand: Brand, board: Board, monday: date) -> list[Event]:
    zone = datetime.now().astimezone().tzinfo
    start = datetime.combine(monday, time(), zone)
    end = start + timedelta(days=7)
    inside = lambda moment: moment is not None and start <= aware(moment).astimezone(zone) < end  # noqa: E731
    events: list[Event] = []

    for publication, title in session.exec(
        select(Publication, ProductionItem.title).join(ProductionItem, ProductionItem.id == Publication.item_id)
        .where(Publication.brand_id == brand.id, Publication.status != "skipped")
    ).all():
        moment = publication.published_at if publication.status == "published" else publication.scheduled_at
        if inside(moment):
            done = " · opublikowano" if publication.status == "published" else ""
            events.append(Event("publish", title, aware(moment), 30, f"{place(session, publication)}{done}",
                                _link(brand, "publishing"),
                                None if done or publication.delivery in IN_DELIVERY else publication.id))

    def daily(when: str, weekday: int, title: str, minutes: int, link: str) -> None:
        hour, minute = map(int, when.split(":"))
        events.append(Event("auto", title, start + timedelta(days=weekday, hours=hour, minutes=minute), minutes,
                            "Automat", link))

    topic_settings = session.get(TopicSettings, brand.id)
    if topic_settings and topic_settings.weekly:
        daily(topic_settings.time, topic_settings.weekday, "Przegląd tematów", 60, _link(brand, "topics"))
    refresh = session.get(RefreshSettings, brand.id)
    for weekday in refresh.days if refresh else []:
        daily(refresh.time, weekday, "Odświeżenie kont", 30, _link(brand, "analysis", "?widok=obserwowane"))

    for item in session.exec(select(ProductionItem).where(ProductionItem.brand_id == brand.id)).all():
        if inside(item.created_at):
            begin, finish = aware(item.created_at), aware(item.updated_at)
            minutes = max(30, min(240, int((finish - begin).total_seconds() // 60)))
            events.append(Event("production", item.title, begin, minutes, item.format, _project(brand, item.id)))

    for entry in board.waiting:
        if inside(entry.at):
            events.append(Event("decision", entry.title, aware(entry.at), 30, entry.detail, entry.link))
    return sorted(events, key=lambda event: event.start)


def _wave(brand: Brand, progress: list[dict], board: Board) -> list[dict]:
    wave = []
    for step, done in zip(STEPS, progress, strict=True):
        running = [e for e in board.running if e.module == step.key]
        waiting = [e for e in board.waiting if e.module == step.key]
        errors = [e for e in board.errors if e.module == step.key]
        if errors:
            state, detail = "error", errors[0].title
        elif waiting:
            state, detail = "waiting", waiting[0].title
        elif running:
            state, detail = "running", f"{len(running)} w toku · {running[0].detail or running[0].title}"
        else:
            state = done["state"]
            detail = "Gotowe" if state == "done" else step.summary
        wave.append({"key": step.key, "name": step.name, "state": state, "detail": detail,
                     "running": len(running), "link": _link(brand, step.key)})
    return wave


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def overview(session: Session, brand: Brand, progress: list[dict], monday: date, moment: datetime) -> dict:
    board = Board()
    _running(session, brand, board)
    _waiting(session, brand, board, moment)
    _errors(session, brand, board)
    return {
        "week": monday.isoformat(),
        "wave": _wave(brand, progress, board),
        "running": [asdict(entry) for entry in board.running],
        "waiting": [asdict(entry) for entry in board.waiting],
        "errors": [asdict(entry) for entry in board.errors],
        "calendar": [asdict(event) for event in _calendar(session, brand, board, monday)],
    }


def brand_overview(session: Session, brand: Brand, monday: date, moment: datetime) -> dict:
    return overview(session, brand, brand_progress(session, brand), monday, moment)


def fingerprint(data: dict) -> str:
    """Skrót stanu: strumień wysyła zdarzenie tylko wtedy, gdy coś się zmieniło."""
    return hashlib.sha256(json.dumps(data, default=str, sort_keys=True).encode()).hexdigest()[:16]
