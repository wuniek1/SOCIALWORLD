import sqlite3
from datetime import timedelta

import pytest
from sqlmodel import Session

from studio.models import ProductionItem, Topic, TopicRun
from studio.services.jobs import STARTED_AT
from tests import fake_claude


@pytest.fixture
def url(brand):
    return f"/api/brands/{brand['id']}/production"


@pytest.fixture(autouse=True)
def reset_fake(monkeypatch):
    monkeypatch.setattr(fake_claude, "review_passed", False)
    monkeypatch.setattr(fake_claude, "quality_passed", True)
    fake_claude.requests.clear()


def project(**extra):
    return {"title": "Kwaśne espresso", "brief": "Porada dla początkujących", "format": "short_video",
            "platform": "instagram", **extra}


def test_needs_claude_and_validates_input(client, url):
    assert "Podłącz Claude" in client.post(url, json=project()).json()["detail"]
    assert client.post(url, json=project(format="podcast")).status_code == 422


def test_draft_review_and_manual_approval(connect, url, brand, monkeypatch):
    client = connect("anthropic")
    asset = client.post(f"/api/brands/{brand['id']}/media",
                        files={"file": ("rolka.mp4", b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 100, "video/mp4")}).json()
    monkeypatch.setitem(fake_claude.DRAFT, "materials", [999, str(asset["id"])])
    item = client.post(url, json=project()).json()
    assert item["status"] == "to_approve" and item["author"] == "scriptwriter"
    assert item["content"]["hashtags"] == ["#kawa", "#espresso", "#domowybarista"]
    assert item["content"]["materials"] == [asset["id"]]
    review = item["review"]
    assert (review["passed"], review["score"]) == (False, 71)
    assert review["issues"] == ["Skróć opis do 2 zdań", "Dodaj napis w 1. sekundzie"]
    assert [(c["name"], c["score"], c["passed"]) for c in review["checks"]] == [
        ("Strażnik marki", 71, False), ("Kontrola jakości", 88, True)]
    draft_request = next(r for r in fake_claude.requests if r["tools"][0]["name"] == "zapisz_szkic")
    assert "rolka.mp4" in draft_request["messages"][0]["content"]
    assert "Jesteś agentem „Scenarzysta”" in fake_claude.system_text(draft_request)
    reviews = [r for r in fake_claude.requests if r["tools"][0]["name"] == "zapisz_ocene"]
    assert ["„Strażnik marki”" in fake_claude.system_text(reviews[0]), "„Kontrola jakości”" in fake_claude.system_text(reviews[1])] == [True, True]
    assert "wizerunku" in reviews[1]["messages"][0]["content"]

    note = client.get("/api/notifications").json()["items"][0]
    assert note["kind"] == "production" and note["title"] == "Szkic do akceptacji: Kwaśne espresso"
    assert note["body"] == "Kontrola: Strażnik marki 71/100, Kontrola jakości 88/100."
    assert note["link"].endswith(f"projekt={item['id']}")

    approved = client.post(f"{url}/{item['id']}/approve").json()
    assert approved["status"] == "approved"
    states = {s["key"]: s["state"] for s in client.get(f"/api/brands/{brand['id']}").json()["progress"]}
    assert states["production"] == "done"
    overview = client.get(url).json()
    assert overview["stats"] == {"approved": 1, "without_changes": 1}
    assert [(i["id"], i["status"], i["title"]) for i in overview["items"]] == [(item["id"], "approved", "Kwaśne espresso")]
    assert client.post(f"{url}/{item['id']}/approve").status_code == 409


def test_revision_sends_feedback_and_previous_version(connect, url):
    client = connect("anthropic")
    item = client.post(url, json=project()).json()
    fake_claude.requests.clear()
    revised = client.post(f"{url}/{item['id']}/revise", json={"feedback": "Mniej żargonu, więcej humoru"}).json()
    assert revised["status"] == "to_approve" and revised["feedback"] == ["Mniej żargonu, więcej humoru"]
    prompt = next(r for r in fake_claude.requests if r["tools"][0]["name"] == "zapisz_szkic")["messages"][0]["content"]
    assert "Poprzednia wersja" in prompt and "Mniej żargonu, więcej humoru" in prompt and "Skróć opis" in prompt
    client.post(f"{url}/{item['id']}/approve")
    assert client.get(url).json()["stats"] == {"approved": 1, "without_changes": 0}


def test_manual_edit_marks_item_edited(connect, url):
    client = connect("anthropic")
    item = client.post(url, json=project(format="graphics")).json()
    content = {**item["content"], "caption": "Krótszy opis."}
    edited = client.put(f"{url}/{item['id']}/content", json=content).json()
    assert edited["edited"] is True and edited["content"]["caption"] == "Krótszy opis."


def test_auto_approval_only_without_issues(connect, url, brand, monkeypatch):
    client = connect("anthropic")
    client.put(f"{url}/settings/approval", json={"approval": "auto"})
    assert client.post(url, json=project()).json()["status"] == "to_approve"
    monkeypatch.setattr(fake_claude, "review_passed", True)
    monkeypatch.setattr(fake_claude, "quality_passed", False)
    blocked = client.post(url, json=project(title="Reklama")).json()
    assert blocked["status"] == "to_approve" and blocked["review"]["issues"] == ["Oznacz współpracę reklamową"]
    monkeypatch.setattr(fake_claude, "quality_passed", True)
    item = client.post(url, json=project(title="Latte w domu")).json()
    assert item["status"] == "approved" and item["auto_approved"] is True
    assert client.get("/api/notifications").json()["items"][0]["title"] == "Zatwierdzono automatycznie: Latte w domu"


def test_video_goes_to_scriptwriter_only_when_enabled(connect, url, brand):
    client = connect("anthropic")
    assert client.post(url, json=project(format="graphics")).json()["author"] == "copywriter"
    client.patch(f"/api/brands/{brand['id']}/team/scriptwriter", json={"enabled": False})
    assert client.post(url, json=project()).json()["author"] == "copywriter"


def test_topics_waiting_for_production(connect, url, brand):
    client = connect("anthropic")
    with Session(client.app.state.engine) as session:
        run = TopicRun(brand_id=brand["id"])
        session.add(run)
        session.flush()
        topic = Topic(brand_id=brand["id"], run_id=run.id, title="Dzień kawy", summary="1 października",
                      status="production")
        session.add(topic)
        session.commit()
        topic_id = topic.id
    assert [t["id"] for t in client.get(url).json()["waiting_topics"]] == [topic_id]
    client.post(url, json=project(topic_id=topic_id))
    assert client.get(url).json()["waiting_topics"] == []
    assert client.post(url, json=project(topic_id=99999)).status_code == 404


def test_budget_applies(connect, url, brand):
    client = connect("anthropic")
    client.put(f"/api/brands/{brand['id']}/budget", json={"monthly_usd": 0})
    assert "budżet" in client.post(url, json=project()).json()["detail"]


def test_interrupted_draft_is_marked_failed_and_listed(connect, url, brand):
    client = connect("anthropic")
    with Session(client.app.state.engine) as session:
        session.add(ProductionItem(brand_id=brand["id"], title="Przerwany", format="graphics", platform="instagram",
                                   updated_at=STARTED_AT - timedelta(seconds=1)))
        session.commit()
    items = client.get(url).json()["items"]
    assert items[0]["title"] == "Przerwany" and items[0]["status"] == "failed" and "zamknięte" in items[0]["error"]
    assert client.delete(f"{url}/{items[0]['id']}").status_code == 204


def test_database_is_free_while_agents_wait_for_claude(connect, url, monkeypatch):
    """Drugie zlecenie nie może czekać na pierwsze: agent nie trzyma zapisu w bazie w trakcie pracy modelu."""
    client = connect("anthropic")
    database = client.app.state.settings.data_dir / "studio.sqlite3"
    original = fake_claude.handler
    locked = []

    def checking(request):
        writer = sqlite3.connect(database, timeout=0.2)
        try:
            writer.execute("BEGIN IMMEDIATE")
            writer.rollback()
        except sqlite3.OperationalError:
            locked.append(True)
        finally:
            writer.close()
        return original(request)

    monkeypatch.setattr(fake_claude, "handler", checking)
    client.post(url, json=project())
    assert locked == []


def test_collaboration_is_chosen_only_for_draft_authors(connect, url, brand):
    client = connect("anthropic")
    team = f"/api/brands/{brand['id']}/team"
    assert {m["agent_key"]: m["collaboration"] for m in client.get(team).json()}["copywriter"] == "single"
    assert client.patch(f"{team}/strategist", json={"collaboration": "two_proposals"}).status_code == 422
    assert client.patch(f"{team}/copywriter", json={"collaboration": "author_reviewer"}).json()["collaboration"] == \
        "author_reviewer"
    assert client.get("/api/catalog").json()["collaborative"] == ["copywriter", "scriptwriter"]


def test_author_and_reviewer_rewrite_the_draft_with_editor_notes(connect, url, brand):
    client = connect("anthropic")
    client.patch(f"/api/brands/{brand['id']}/team/copywriter", json={"collaboration": "author_reviewer"})
    fake_claude.requests.clear()
    item = client.post(url, json=project(format="graphics")).json()
    tools = [request["tools"][0]["name"] for request in fake_claude.requests]
    assert tools[:6] == ["zapisz_sposob_opowiadania", "zapisz_pomysly", "zapisz_kierunek", "zapisz_szkic", "zapisz_uwagi", "zapisz_szkic"]
    rewrite = fake_claude.requests[5]["messages"][0]["content"]
    assert "Uwagi redaktora prowadzącego" in rewrite and "Hak jest za długi" in rewrite
    assert fetch(client, url, item["id"])["status"] in {"to_approve", "approved"}
    costs = {p["key"]: p["spent"] for p in client.get("/api/costs").json()["purposes"]}
    assert costs["production_edit"] > 0


def test_gpt_reviews_a_claude_draft_when_connected(connect, url, brand):
    from tests import fake_openai

    client = connect("anthropic", "openai")
    client.patch(f"/api/brands/{brand['id']}/team/copywriter", json={"collaboration": "author_reviewer"})
    fake_openai.forms.clear()
    item = client.post(url, json=project(format="graphics")).json()
    assert [f["text"]["format"]["name"] for f in fake_openai.forms][0] == "zapisz_uwagi"
    assert fetch(client, url, item["id"])["author_model"] == "Claude + GPT"


def test_two_proposals_to_choose_from(connect, url, brand):
    client = connect("anthropic")
    client.patch(f"/api/brands/{brand['id']}/team/copywriter", json={"collaboration": "two_proposals"})
    fake_claude.requests.clear()
    item = client.post(url, json=project(format="graphics")).json()
    drafts = [r for r in fake_claude.requests if r["tools"][0]["name"] == "zapisz_szkic"]
    assert len(drafts) == 2 and "To druga propozycja" in drafts[1]["messages"][0]["content"]
    current = fetch(client, url, item["id"])
    assert current["alternative"]["content"]["hook"] and current["alternative"]["review"]["checks"]
    swapped = client.post(f"{url}/{item['id']}/alternative").json()
    assert swapped["content"] == current["alternative"]["content"]
    assert swapped["alternative"]["content"] == current["content"]
    client.patch(f"/api/brands/{brand['id']}/team/copywriter", json={"collaboration": "single"})
    single = client.post(url, json=project(format="graphics", title="Bez drugiej propozycji")).json()
    assert client.post(f"{url}/{single['id']}/alternative").status_code == 409


def fetch(client, url, item_id):
    return next(item for item in client.get(url).json()["items"] if item["id"] == item_id)


def own_agent(client, brand, **extra):
    data = {"name": "Radca prawny", "duty": "Pilnuje granic porady prawnej.", "task": "check",
            "instructions": "Sprawdź, czy materiał odsyła do prawnika i nic nie obiecuje.", **extra}
    return client.post(f"/api/brands/{brand['id']}/team", json=data).json()["agent_key"]


def test_own_checker_reviews_every_draft_until_switched_off(connect, url, brand):
    client = connect("anthropic")
    key = own_agent(client, brand)
    item = client.post(url, json=project()).json()
    assert [check["name"] for check in item["review"]["checks"]] == ["Strażnik marki", "Kontrola jakości", "Radca prawny"]
    request = [r for r in fake_claude.requests if r["tools"][0]["name"] == "zapisz_ocene"][-1]
    assert "Jesteś agentem „Radca prawny”" in fake_claude.system_text(request)
    assert "Pilnuje granic" in fake_claude.system_text(request) and "odsyła do prawnika" in fake_claude.system_text(request)

    client.patch(f"/api/brands/{brand['id']}/team/{key}", json={"enabled": False})
    second = client.post(url, json=project(title="Drugi materiał")).json()
    assert len(second["review"]["checks"]) == 2


def test_own_checker_blocks_automatic_approval(connect, url, brand, monkeypatch):
    client = connect("anthropic")
    client.put(f"{url}/settings/approval", json={"approval": "auto"})
    own_agent(client, brand)
    monkeypatch.setattr(fake_claude, "review_passed", False)
    assert client.post(url, json=project()).json()["status"] == "to_approve"


def test_own_author_writes_the_draft_and_can_be_removed_later(connect, url, brand):
    client = connect("anthropic")
    key = own_agent(client, brand, name="Tata z bloga", task="author")
    item = client.post(url, json=project(author=key)).json()
    draft = next(r for r in fake_claude.requests if r["tools"][0]["name"] == "zapisz_szkic")
    assert item["author"] == key and "„Tata z bloga”" in fake_claude.system_text(draft)
    assert client.get(url).json()["items"][0]["author_name"] == "Tata z bloga"
    assert client.post(url, json=project(author="wlasny-nieznany")).status_code == 409

    client.delete(f"/api/brands/{brand['id']}/team/{key}")
    assert client.get(url).json()["items"][0]["author_name"] == "Usunięty agent"
    revised = client.post(f"{url}/{item['id']}/revise", json={"feedback": "Krócej, proszę"}).json()
    assert revised["author"] == "scriptwriter" and revised["status"] == "to_approve"
