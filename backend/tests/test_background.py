from datetime import datetime, timedelta

import pytest
from sqlmodel import Session

from studio.models import RefreshSettings
from studio.services import connections, jobs, refresh_jobs
from tests import fake_apify, fake_youtube


@pytest.fixture
def sources(client, monkeypatch):
    monkeypatch.setattr(connections, "check", lambda provider, secret: connections.CheckResult(True, "ok"))
    fake_youtube.install(client.app)
    fake_apify.calls.clear()
    client.put("/api/integrations/apify", json={"secret": "apify_api_good"})
    client.put("/api/integrations/youtube", json={"secret": "AIza-good"})
    return client


def watch(client, brand, address, role="competitor"):
    client.post(f"/api/brands/{brand['id']}/channels", json={"address": address, "role": role})


def test_refresh_settings_and_schedule(sources, brand):
    url = f"/api/brands/{brand['id']}/channels/refresh-settings"
    assert sources.get(url).json()["days"] == []
    assert sources.put(url, json={"days": [0, 2, 4], "time": "06:00"}).status_code == 422  # najwyżej 2 razy w tygodniu
    assert sources.put(url, json={"days": [7], "time": "06:00"}).status_code == 422
    assert sources.put(url, json={"days": [3, 0], "time": "06:00"}).json()["days"] == [0, 3]
    morning = datetime(2026, 12, 21, 5, 0).astimezone()  # poniedziałek
    later = datetime(2026, 12, 21, 6, 30).astimezone()
    with Session(sources.app.state.engine) as session:
        assert refresh_jobs.due_brands(session, later) == []  # bez kont nie ma czego odświeżać
    watch(sources, brand, "https://www.tiktok.com/@barista.ola")
    with Session(sources.app.state.engine) as session:
        assert refresh_jobs.due_brands(session, morning) == []
        assert refresh_jobs.due_brands(session, later) == [brand["id"]]
        settings = session.get(RefreshSettings, brand["id"])
        settings.last_run_at = later
        session.add(settings)
        session.commit()
        assert refresh_jobs.due_brands(session, later) == []  # już dziś odświeżone
        assert refresh_jobs.due_brands(session, later + timedelta(days=1)) == []  # wtorek nie jest wybrany
        assert refresh_jobs.due_brands(session, later + timedelta(days=3)) == [brand["id"]]  # czwartek


def test_scheduled_refresh_updates_accounts_and_notifies(sources, brand):
    sources.put(f"/api/brands/{brand['id']}/channels/refresh-settings", json={"days": [datetime.now().weekday()], "time": "06:00"})
    watch(sources, brand, "https://www.tiktok.com/@barista.ola")
    watch(sources, brand, "https://www.instagram.com/kawa.mistrz/")
    refresh_jobs.check_due(sources.app.state.jobs, datetime.now().astimezone().replace(hour=23, minute=0))

    channels = sources.get(f"/api/brands/{brand['id']}/channels").json()
    assert all(c["synced_at"] for c in channels)
    settings = sources.get(f"/api/brands/{brand['id']}/channels/refresh-settings").json()
    assert settings["last_result"].startswith("Odświeżono 2 z 2 kont, w tym 2 konkurencji.")
    note = sources.get("/api/notifications").json()["items"][0]
    assert note["kind"] == "refresh" and note["brand"] == "Kawa Testowa" and note["tone"] == "ok"
    assert note["link"].endswith("/analiza?widok=obserwowane")


def test_refresh_respects_budget(sources, brand):
    sources.put(f"/api/brands/{brand['id']}/budget", json={"monthly_usd": 0})
    watch(sources, brand, "https://www.tiktok.com/@barista.ola")
    refresh_jobs.run(sources.app.state.jobs, brand["id"])
    note = sources.get("/api/notifications").json()["items"][0]
    assert note["tone"] == "error" and "budżet" in note["body"]
    assert fake_apify.calls == []


def test_report_and_topics_notify_and_read_state(connect, brand):
    client = connect("anthropic")
    watch(client, brand, "https://www.instagram.com/kawa.mistrz/")
    client.post(f"/api/brands/{brand['id']}/reports")
    client.post(f"/api/brands/{brand['id']}/topics/run")
    feed = client.get("/api/notifications").json()
    assert [n["kind"] for n in feed["items"]] == ["topics", "report"] and feed["unread"] == 2
    assert feed["items"][1]["title"] == "Raport gotowy: Kawa Testowa"
    newest = feed["items"][0]["id"]
    assert client.get(f"/api/notifications?after={newest}").json()["items"] == []
    assert client.post("/api/notifications/read").json()["unread"] == 0
    left = client.delete(f"/api/notifications/{newest}").json()["items"]
    assert [n["kind"] for n in left] == ["report"]
    assert client.delete("/api/notifications").json() == {"items": [], "unread": 0}


def test_scheduler_survives_a_failing_check(client):
    calls = []

    def broken(_context, _moment):
        raise RuntimeError("awaria")

    def working(_context, _moment):
        calls.append("ok")

    jobs.run_checks(client.app.state.jobs, [broken, working], datetime.now().astimezone())
    assert calls == ["ok"]
    logs = list((client.app.state.settings.data_dir / "logs").glob("harmonogram-*.txt"))
    assert logs and "awaria" in logs[0].read_text(encoding="utf-8")
