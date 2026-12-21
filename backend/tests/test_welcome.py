from datetime import datetime, timedelta


def test_name_is_saved_once_and_greets(client):
    assert client.get("/api/profile").json() == {"name": ""}
    assert client.put("/api/profile", json={"name": ""}).status_code == 422
    assert client.put("/api/profile", json={"name": "  Adam "}).json() == {"name": "Adam"}
    assert client.get("/api/welcome").json()["name"] == "Adam"


def test_welcome_gathers_decisions_and_next_publications_from_all_brands(connect, brand, brand_payload):
    client = connect("anthropic")
    other = client.post("/api/brands", json={**brand_payload, "name": "Druga marka"}).json()
    base = f"/api/brands/{brand['id']}"
    waiting = client.post(f"{base}/production", json={"title": "Do akceptacji", "format": "graphics",
                                                      "platform": "instagram"}).json()
    ready = client.post(f"{base}/production", json={"title": "Gotowy", "format": "graphics",
                                                    "platform": "instagram"}).json()
    client.post(f"{base}/production/{ready['id']}/approve")
    later = (datetime.now().astimezone() + timedelta(days=20)).isoformat()
    client.post(f"{base}/publishing", json={"item_id": ready["id"], "platform": "instagram", "scheduled_at": later})

    data = client.get("/api/welcome").json()
    assert [b["name"] for b in data["brands"]] == ["Kawa Testowa", "Druga marka"]
    assert data["brands"][0]["waiting"] == 1 and data["brands"][1]["waiting"] == 0
    assert len(data["brands"][0]["wave"]) == 5
    assert [(w["brand"], w["title"]) for w in data["waiting"]] == [("Kawa Testowa", f"Akceptuj: {waiting['title']}")]
    assert [(u["brand"], u["title"]) for u in data["upcoming"]] == [("Kawa Testowa", "Gotowy")]
    assert other["id"] not in {w["brand_id"] for w in data["waiting"]}
