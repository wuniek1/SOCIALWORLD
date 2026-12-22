"""Pętla: wyniki publikacji → propozycje wniosków → decyzja właściciela → następne materiały."""

from datetime import timedelta

import pytest
from sqlmodel import Session, select

from studio.models import Brand, MemoryEntry, ProductionItem, Publication, Report, TopicSettings, now
from studio.services import lessons, portable, results, topics
from studio.services.prompts import system_prompt
from tests import fake_claude


@pytest.fixture
def published(connect, brand):
    """Sześć publikacji sprzed 5 dni: jedna mocna, cztery zwykłe i jedna słaba."""
    client = connect("anthropic")
    fake_claude.requests.clear()
    with Session(client.app.state.engine) as session:
        for number, views in enumerate((9000, 1000, 1000, 1000, 1000, 100)):
            item = ProductionItem(brand_id=brand["id"], title=f"Materiał {number}", format="graphics", platform="instagram",
                                  status="approved", content={"hook": f"Hak {number}"})
            session.add(item)
            session.flush()
            moment = now() - timedelta(days=5)
            session.add(Publication(brand_id=brand["id"], item_id=item.id, platform="instagram", scheduled_at=moment,
                                    published_at=moment, status="published", metrics={"views": views}))
        session.commit()
    return client


def _proposed(client, brand):
    return client.get(f"/api/brands/{brand['id']}/publishing/insights").json()["insights"]


def test_results_compare_with_usual_post_and_reach_topics(published, brand):
    with Session(published.app.state.engine) as session:
        facts = results.facts(session, brand["id"])
        assert "zadziałało: „Materiał 0”" in facts and "9,0×" in facts and "bez echa: „Materiał 5”" in facts
        assert "Materiał 2" not in facts
        session.add(Report(brand_id=brand["id"], title="Raport", status="done", content={"gaps": ["Nikt nie mówi o wodzie"]}))
        session.commit()
        owner = session.get(Brand, brand["id"])
        prompt = topics.research_prompt(owner, "", topics.experience(session, owner))
    assert "Materiał 0" in prompt and "Nikt nie mówi o wodzie" in prompt


def test_fresh_or_incomparable_results_teach_nothing(published, brand):
    with Session(published.app.state.engine) as session:
        for publication in session.exec(select(Publication)).all():
            publication.published_at = now()
            session.add(publication)
        session.commit()
        assert results.facts(session, brand["id"]) == ""


def test_weekly_lessons_wait_for_decision_and_catch_up(published, brand):
    context, moment = published.app.state.jobs, now()
    lessons.check_due(context, moment)
    lessons.check_due(context, moment + timedelta(days=1))
    first, second = _proposed(published, brand)
    assert first["evidence"] == 3 and second["evidence"] == 0
    assert [n["kind"] for n in published.get("/api/notifications").json()["items"]].count("lessons") == 1
    base = f"/api/brands/{brand['id']}"
    waiting = published.get(f"{base}/overview").json()["waiting"]
    assert any(entry["title"] == "Przejrzyj wnioski z wyników: 2" for entry in waiting)

    def prompt():
        with Session(published.app.state.engine) as session:
            return system_prompt(session, session.get(Brand, brand["id"]), "graphic_designer")

    assert first["text"] not in prompt()
    assert first["id"] not in [entry["id"] for entry in published.get(f"{base}/memory").json()]
    published.patch(f"{base}/memory/{first['id']}", json={"status": "active"})
    published.patch(f"{base}/memory/{second['id']}", json={"status": "rejected"})
    assert first["text"] in prompt() and second["text"] not in prompt() and "do sprawdzenia" not in prompt()
    assert _proposed(published, brand) == []

    lessons.check_due(context, moment + timedelta(days=20))
    assert _proposed(published, brand) == []  # nic nowego nie dojrzało, więc nie płacimy za ten sam wniosek


def test_newer_lesson_replaces_outdated_one(published, brand):
    base = f"/api/brands/{brand['id']}"
    old = published.post(f"{base}/memory", json={"kind": "insight", "text": "TikTok zawsze wygrywa."}).json()
    newer = published.post(f"{base}/publishing/insights").json()["insights"][1]
    assert newer["replaces"] == old["id"]
    published.patch(f"{base}/memory/{newer['id']}", json={"status": "active"})
    assert {entry["id"]: entry["status"] for entry in published.get(f"{base}/memory").json()}[old["id"]] == "off"
    with Session(published.app.state.engine) as session:
        assert "do sprawdzenia" in system_prompt(session, session.get(Brand, brand["id"]), "copywriter")


def test_switched_off_schedule_and_missing_results(published, brand):
    with Session(published.app.state.engine) as session:
        settings = session.get(TopicSettings, brand["id"]) or TopicSettings(brand_id=brand["id"])
        settings.weekly = False
        session.add(settings)
        publication = session.exec(select(Publication)).first()
        publication.metrics = {}
        session.add(publication)
        session.commit()
    lessons.check_due(published.app.state.jobs, now())
    assert _proposed(published, brand) == []
    waiting = published.get(f"/api/brands/{brand['id']}/overview").json()["waiting"]
    assert any(entry["title"] == "Uzupełnij wyniki publikacji: 1" for entry in waiting)


def test_direction_knows_results_and_proposals_stay_out_of_export(published, brand):
    published.post(f"/api/brands/{brand['id']}/production", json={"title": "Nowy", "format": "graphics", "platform": "instagram"})
    sent = next(str(body) for body in fake_claude.requests if "Wymyśl, czym ma być ten materiał" in str(body))
    assert "Materiał 0" in sent and "9,0×" in sent
    published.post(f"/api/brands/{brand['id']}/publishing/insights")
    with Session(published.app.state.engine) as session:
        assert session.exec(select(MemoryEntry).where(MemoryEntry.status == "proposed")).all()
        data = portable.build_manifest(session, published.app.state.settings.data_dir, session.get(Brand, brand["id"]), False)
    assert not [entry for entry in data.memory if entry.kind == "insight"]
