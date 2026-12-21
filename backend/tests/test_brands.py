def test_create_brand_builds_starter_team_and_memory(client, brand):
    team = client.get(f"/api/brands/{brand['id']}/team").json()
    keys = {member["agent_key"] for member in team}
    assert {"producer", "strategist", "trend_analyst", "copywriter", "brand_guardian", "quality_control"} <= keys
    assert {"scriptwriter", "graphic_designer", "publisher"} <= keys
    assert "cgi_designer" not in keys

    memory = client.get(f"/api/brands/{brand['id']}/memory").json()
    assert {entry["text"] for entry in memory} == {"Tak: Mów na Ty", "Tak: Konkretne przykłady", "Unikaj: Żargon baristów"}


def test_progress_marks_brand_step_done(brand):
    states = {step["key"]: step["state"] for step in brand["progress"]}
    assert states["brand"] == "done"
    assert states["topics"] == "todo"
    assert states["production"] == "todo"
    assert states["publishing"] == "planned"


def test_update_replaces_brand_dna_rules(client, brand, brand_payload):
    brand_payload["voice_do"] = "Krótkie zdania"
    brand_payload["voice_avoid"] = ""
    client.put(f"/api/brands/{brand['id']}", json=brand_payload)
    memory = client.get(f"/api/brands/{brand['id']}/memory").json()
    assert [entry["text"] for entry in memory] == ["Tak: Krótkie zdania"]


def test_rejects_unknown_platform_and_bad_color(client, brand_payload):
    brand_payload["platforms"] = ["myspace"]
    assert client.post("/api/brands", json=brand_payload).status_code == 422
    brand_payload["platforms"] = ["instagram"]
    brand_payload["colors"] = {"primary": "zielony"}
    assert client.post("/api/brands", json=brand_payload).status_code == 422


def test_missing_brand_returns_404(client):
    assert client.get("/api/brands/nope").status_code == 404


def test_brand_can_start_with_own_accounts(client, brand_payload):
    brand_payload["accounts"] = [
        {"platform": "instagram", "address": "https://www.instagram.com/kawa.testowa/"},
        {"platform": "youtube", "address": "https://www.youtube.com/@kawatestowa"},
    ]
    brand = client.post("/api/brands", json=brand_payload).json()
    own = client.get(f"/api/brands/{brand['id']}/channels?role=own").json()
    assert sorted((c["platform"], c["handle"]) for c in own) == [("instagram", "@kawa.testowa"), ("youtube", "@kawatestowa")]


def test_invalid_account_link_stops_brand_creation(client, brand_payload):
    brand_payload["accounts"] = [{"platform": "instagram", "address": "https://www.instagram.com/p/abc/"}]
    response = client.post("/api/brands", json=brand_payload)
    assert response.status_code == 422
    assert response.json()["detail"].startswith("Instagram:")
    assert client.get("/api/brands").json() == []
