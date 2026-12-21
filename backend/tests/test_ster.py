from studio.services import costs
from tests import fake_claude


def test_command_becomes_plan_without_ordering_anything(connect, brand):
    client = connect("anthropic")
    base = f"/api/brands/{brand['id']}"
    plan = client.post(f"{base}/ster", json={"text": "Zrób rolkę o pierwszej kawie z młynka na piątek"}).json()

    assert plan["title"] == "Pierwsza kawa z młynka ręcznego"
    assert plan["format"] == "short_video" and plan["platform"] == "instagram"  # serwis spoza marki zamieniony
    assert plan["segment_id"] is None and plan["publish_at"].startswith("2099-01-02T18:00")
    assert "Planowana publikacja: piątek 02.01.2099, 18:00." in plan["brief"]
    assert [s["agent"] for s in plan["steps"]][2:] == ["Ty", "Wave Studio", "High Tide"]
    assert plan["steps"][1]["agent"] == "Strażnik marki i Kontrola jakości"
    assert client.get(f"{base}/production").json()["items"] == []
    assert costs.PURPOSES["ster_plan"] in [p["name"] for p in client.get("/api/costs").json()["purposes"]]


def test_command_can_use_the_last_report(connect, brand):
    client = connect("anthropic", "youtube")
    base = f"/api/brands/{brand['id']}"
    ask = {"text": "Zrób karuzelę z ostatniego raportu"}
    client.post(f"{base}/ster", json=ask)
    assert "o raporcie): brak" in fake_claude.requests[-1]["messages"][0]["content"]
    client.post(f"{base}/channels", json={"address": "@gigant", "role": "competitor", "platform": "youtube"})
    client.post(f"{base}/reports")
    client.post(f"{base}/ster", json=ask)
    assert "Wnioski: " in fake_claude.requests[-1]["messages"][0]["content"]


def test_past_date_is_dropped_and_short_command_rejected(connect, brand, monkeypatch):
    client = connect("anthropic")
    base = f"/api/brands/{brand['id']}"
    monkeypatch.setattr(fake_claude, "PLAN_DATE", "2001-01-01T10:00")
    plan = client.post(f"{base}/ster", json={"text": "Karuzela o espresso na weekend"}).json()
    assert plan["publish_at"] is None and "Planowana publikacja" not in plan["brief"]
    assert "termin wybierzesz w High Tide" in plan["steps"][-1]["task"]
    assert client.post(f"{base}/ster", json={"text": "krótko"}).status_code == 422


def test_plan_needs_a_connected_model(client, brand):
    assert client.post(f"/api/brands/{brand['id']}/ster", json={"text": "Zrób rolkę o kawie"}).status_code == 409
