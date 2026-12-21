import json
from datetime import datetime, timedelta

import pytest
from sqlmodel import Session, select

from studio.models import TopicRun, TopicSettings, Usage
from studio.services import topic_jobs
from studio.services.topics import Scores, score
from tests import fake_claude, fake_openai


@pytest.fixture
def url(brand):
    return f"/api/brands/{brand['id']}/topics"


def test_score_weights_and_verification():
    scores = Scores(momentum=90, reach=70, fit=95, freshness=100)
    assert score(scores, "potwierdzony") == 89
    assert score(scores, "niepotwierdzony") == 44


def test_run_needs_claude(client, url):
    response = client.post(f"{url}/run")
    assert response.status_code == 409
    assert "Claude" in response.json()["detail"]


def test_review_with_gpt_verification(connect, url, brand):
    client = connect("anthropic", "openai")
    fake_openai.calls.clear()
    run = client.post(f"{url}/run").json()
    latest = client.get(f"{url}/runs/latest").json()
    assert latest["id"] == run["id"] and latest["status"] == "done"
    assert latest["market_summary"].startswith("Rynek kawy")

    topics = client.get(url).json()
    assert [t["title"] for t in topics] == ["Kawa na prezent świąteczny", "Nowe badanie o kofeinie"]
    assert topics[0]["verification"] == "potwierdzony" and topics[0]["score"] == 89
    assert topics[1]["verification"] == "niepotwierdzony" and topics[1]["score"] < 40
    request = json.loads(fake_openai.calls[0])
    assert request["model"] == "gpt-6.3-astra" and request["tools"] == [{"type": "web_search", "search_context_size": "low"}]

    with Session(client.app.state.engine) as session:
        purposes = [u.purpose for u in session.exec(select(Usage)).all()]
        providers = {u.provider for u in session.exec(select(Usage)).all()}
    assert purposes == ["topics_research", "topics_form", "topics_verification"]
    assert providers == {"anthropic", "openai"}


def test_without_gpt_topics_are_unverified_and_repeats_are_skipped(connect, url):
    client = connect("anthropic")
    client.post(f"{url}/run")
    first = client.get(url).json()
    assert {t["verification"] for t in first} == {"brak weryfikacji"}
    assert any("OpenAI" in note for note in client.get(f"{url}/runs/latest").json()["notes"])

    client.post(f"{url}/run")
    latest = client.get(f"{url}/runs/latest").json()
    assert any("już były" in note for note in latest["notes"])
    assert len(client.get(url).json()) == 2


def test_status_changes_and_topics_step_progress(connect, url, brand):
    client = connect("anthropic")
    client.post(f"{url}/run")
    topic = client.get(url).json()[0]
    assert client.patch(f"{url}/{topic['id']}", json={"status": "wrong"}).status_code == 422
    client.patch(f"{url}/{topic['id']}", json={"status": "production"})
    assert [t["title"] for t in client.get(f"{url}?status=production").json()] == [topic["title"]]
    states = {s["key"]: s["state"] for s in client.get(f"/api/brands/{brand['id']}").json()["progress"]}
    assert states["topics"] == "done"


def test_settings_validation(client, url):
    assert client.get(f"{url}/settings").json()["weekday"] == 0  # domyślnie poniedziałek, raz w tygodniu
    assert client.put(f"{url}/settings", json={"weekly": True, "weekday": 0, "time": "25:00"}).status_code == 422
    assert client.put(f"{url}/settings", json={"weekly": True, "weekday": 7, "time": "07:00"}).status_code == 422
    saved = client.put(f"{url}/settings", json={"weekly": False, "weekday": 3, "time": "06:45", "focus": " prezenty "}).json()
    assert (saved["weekly"], saved["weekday"], saved["time"], saved["focus"]) == (False, 3, "06:45", "prezenty")


def test_scheduler_runs_once_a_week_on_chosen_day(client, brand):
    from studio.models import Brand

    with Session(client.app.state.engine) as session:
        row = session.get(Brand, brand["id"])
        row.created_at = datetime(2026, 12, 20, 12, 0).astimezone()
        session.add(row)
        session.add(TopicSettings(brand_id=brand["id"], weekday=0, time="07:30"))
        session.commit()
        morning = datetime(2026, 12, 21, 7, 0).astimezone()  # poniedziałek
        later = datetime(2026, 12, 21, 8, 0).astimezone()
        assert topic_jobs.due_brands(session, morning) == []
        assert topic_jobs.due_brands(session, later) == [brand["id"]]
        session.add(TopicRun(brand_id=brand["id"], trigger="schedule", status="done", started_at=later))
        session.commit()
        assert topic_jobs.due_brands(session, later) == []
        assert topic_jobs.due_brands(session, later + timedelta(days=1)) == []  # wtorek: nie w ten dzień
        assert topic_jobs.due_brands(session, later + timedelta(days=7)) == [brand["id"]]


def test_scheduler_waits_until_next_week_for_new_brand(client, brand):
    from studio.models import Brand

    with Session(client.app.state.engine) as session:
        row = session.get(Brand, brand["id"])
        row.created_at = datetime(2026, 12, 21, 10, 0).astimezone()
        session.add(row)
        session.commit()
        assert topic_jobs.due_brands(session, datetime(2026, 12, 21, 11, 0).astimezone()) == []
        assert topic_jobs.due_brands(session, datetime(2026, 12, 28, 7, 45).astimezone()) == [brand["id"]]


def test_messy_model_output_is_tidied_not_rejected():
    from studio.services.topics import TopicsForm

    form = TopicsForm.model_validate({"market_summary": "Krótko.", "topics": [{
        "title": "  Kawa   na prezent ", "summary": "x" * 900, "why_now": None, "category": "Wydarzenia",
        "sources": [{"url": "https://example.pl/a"}, {"url": "ftp://zly"}],
        "scores": {"momentum": "90", "reach": 0.7, "fit": "95%", "freshness": 140},
        "idea": {"format": "rolka"},
    }, {"title": "Bez źródła", "sources": []}]})
    topic = form.topics[0]
    assert topic.title == "Kawa na prezent"
    assert len(topic.summary) == 700 and topic.summary.endswith("…")
    assert topic.category == "wydarzenie"
    assert [s.url for s in topic.sources] == ["https://example.pl/a"]
    assert (topic.sources[0].publisher, topic.sources[0].date) == ("example.pl", "brak daty")
    assert topic.scores.model_dump() == {"momentum": 90, "reach": 70, "fit": 95, "freshness": 100}
    assert len(form.topics) == 1


def test_failed_review_is_logged(connect, url, monkeypatch):
    from tests import fake_claude

    client = connect("anthropic")
    monkeypatch.setitem(fake_claude.TOPICS, "topics", [{"title": "Bez źródła", "sources": []}])
    client.post(f"{url}/run")
    latest = client.get(f"{url}/runs/latest").json()
    assert latest["status"] == "failed" and "data/logs" in latest["error"]
    assert list((client.app.state.settings.data_dir / "logs").glob("tematy-*.txt"))


def test_topics_sent_as_text_are_recovered_or_rejected_for_correction():
    import json

    from pydantic import ValidationError

    from studio.services.topics import TopicsForm
    from tests.fake_claude import TOPICS

    as_text = TopicsForm.model_validate({"market_summary": "Rynek.", "topics": json.dumps(TOPICS["topics"])})
    assert len(as_text.topics) == 2
    with pytest.raises(ValidationError):
        TopicsForm.model_validate({"market_summary": "Rynek.", "topics": '\n<invoke name="zapisz_tematy">\n</invoke>\n'})



def test_prompt_caching_and_light_model_for_the_topics_form(connect, url, monkeypatch):
    from studio.models import Usage
    from studio.services import costs

    monkeypatch.setitem(fake_claude.CACHE, "read", 900)
    client = connect("anthropic")
    fake_claude.requests.clear()
    client.post(f"{url}/run")
    form = fake_claude.requests[0]  # atrapa zapisuje zapytania z formularzem; research robi model główny
    assert form["model"] == "claude-haiku-5-5"
    assert form["system"][0]["cache_control"] == {"type": "ephemeral"}
    with Session(client.app.state.engine) as session:
        rows = session.exec(select(Usage).where(Usage.purpose == "topics_form")).all()
        assert rows[0].model == "claude-haiku-5-5" and rows[0].cache_read_tokens == 900
        prices = costs.price_table(session)
        expected = 1200 * 0.10e-6 + 800 * 0.50e-6 + 900 * 0.01e-6
        assert costs.cost(rows[0], prices) == pytest.approx(expected)
