from datetime import datetime, timedelta

from sqlmodel import Session

from studio.api.overview import state_of
from studio.models import Channel, ProductionItem, ProductionVideo, RefreshSettings, TopicSettings


def _wave(data):
    return {step["key"]: step for step in data["wave"]}


def test_fresh_brand_has_quiet_wave_with_module_names(client, brand):
    data = client.get(f"/api/brands/{brand['id']}/overview").json()
    wave = _wave(data)
    assert [s["name"] for s in data["wave"]] == ["Brand Compass", "Virtual Hunter", "Amber Finder", "Wave Studio",
                                                 "High Tide"]
    assert wave["brand"]["state"] == "done" and wave["topics"]["state"] == "todo"
    assert data["running"] == data["waiting"] == data["errors"] == []


def test_parallel_work_decision_and_error_each_show_on_their_module(connect, brand):
    client = connect("anthropic")
    base = f"/api/brands/{brand['id']}"
    item = client.post(f"{base}/production", json={"title": "Kwaśne espresso", "format": "graphics",
                                                   "platform": "instagram"}).json()
    with Session(client.app.state.engine) as session:
        session.add(ProductionItem(brand_id=brand["id"], title="Rolka w toku", format="short_video",
                                   platform="tiktok", status="generating"))
        broken = ProductionItem(brand_id=brand["id"], title="Rolka", format="short_video", platform="tiktok",
                                status="approved")
        session.add(broken)
        session.flush()
        session.add(ProductionVideo(item_id=broken.id, status="generating", stage="Montaż"))
        session.add(Channel(brand_id=brand["id"], platform="instagram", role="competitor", external_id="x",
                            handle="konkurent", error="Profil jest prywatny."))
        session.commit()

    data = client.get(f"{base}/overview").json()
    wave = _wave(data)
    assert wave["analysis"]["state"] == "error" and "konkurent" in wave["analysis"]["detail"]
    assert wave["production"]["state"] == "waiting" and wave["production"]["running"] == 2
    assert {e["detail"] for e in data["running"]} == {"Autor pisze szkic", "Montaż"}
    assert data["waiting"][0]["link"].endswith(f"projekt={item['id']}")
    kinds = {event["kind"] for event in data["calendar"]}
    assert {"production", "decision"} <= kinds


def test_calendar_places_publications_and_automations_in_the_chosen_week(connect, brand):
    client = connect("anthropic")
    base = f"/api/brands/{brand['id']}"
    item = client.post(f"{base}/production", json={"title": "Espresso", "format": "graphics",
                                                   "platform": "instagram"}).json()
    client.post(f"{base}/production/{item['id']}/approve")
    past = (datetime.now().astimezone() - timedelta(minutes=5)).isoformat()
    client.post(f"{base}/publishing", json={"item_id": item["id"], "platform": "instagram", "scheduled_at": past})
    with Session(client.app.state.engine) as session:
        session.merge(TopicSettings(brand_id=brand["id"], weekly=True, weekday=2, time="07:30"))
        session.merge(RefreshSettings(brand_id=brand["id"], days=[0, 3], time="06:00"))
        session.commit()

    data = client.get(f"{base}/overview").json()
    assert _wave(data)["publishing"]["state"] == "waiting"
    auto = [e for e in data["calendar"] if e["kind"] == "auto"]
    assert sorted(e["title"] for e in auto) == ["Odświeżenie kont", "Odświeżenie kont", "Przegląd tematów"]
    published = [e for e in data["calendar"] if e["kind"] == "publish"]
    assert [e["title"] for e in published] == ["Espresso"] and published[0]["publication"]

    later = (datetime.now() + timedelta(days=21)).date().isoformat()
    other = client.get(f"{base}/overview", params={"week": later}).json()
    assert other["week"] != data["week"] and not [e for e in other["calendar"] if e["kind"] == "publish"]
    assert len([e for e in other["calendar"] if e["kind"] == "auto"]) == 3


def test_stream_state_changes_only_when_something_happens(client, brand):
    engine = client.app.state.engine
    first = state_of(engine, brand["id"])
    assert first == state_of(engine, brand["id"])
    with Session(engine) as session:
        session.add(ProductionItem(brand_id=brand["id"], title="Nowy", format="graphics", platform="instagram"))
        session.commit()
    assert state_of(engine, brand["id"]) != first
    assert state_of(engine, "nie-ma") == ""
    assert client.get("/api/brands/nie-ma/stream").status_code == 404


def test_many_broken_watched_accounts_make_one_entry(client, brand):
    with Session(client.app.state.engine) as session:
        for number in range(3):
            session.add(Channel(brand_id=brand["id"], role="competitor", external_id=str(number), error="Profil prywatny."))
        session.add(Channel(brand_id=brand["id"], role="own", external_id="moje", handle="@moje", error="Zmieniona nazwa."))
        session.commit()
    watched, own = client.get(f"/api/brands/{brand['id']}/overview").json()["errors"]
    assert watched["title"].endswith(": 3") and watched["count"] == 3 and watched["link"].endswith("&bledy=1")
    assert "@moje" in own["title"] and own["link"].endswith("/konta")
