from studio.services.team import starter_agents


def keys(formats):
    return {agent.key for agent in starter_agents(formats)}


def test_starter_team_sizes_follow_formats():
    assert keys(["graphics"]) == {
        "producer", "strategist", "trend_analyst", "copywriter", "brand_guardian", "quality_control",
        "art_director", "graphic_designer", "photographer", "publisher",
    }
    assert "cgi_designer" in keys(["cgi"])
    assert len(keys(["graphics", "photos", "short_video", "long_video", "cgi"])) == 17


def test_core_agent_cannot_be_disabled(client, brand):
    response = client.patch(f"/api/brands/{brand['id']}/team/brand_guardian", json={"enabled": False})
    assert response.status_code == 422


def test_change_model_skills_and_reset(client, brand):
    url = f"/api/brands/{brand['id']}/team/scriptwriter"
    updated = client.patch(url, json={"model": "claude", "skills": ["hook_3s", "storytelling"]}).json()
    assert updated["model"] == "claude"
    assert updated["skills"] == ["hook_3s", "storytelling"]
    reset = client.post(f"{url}/reset").json()
    assert reset["model"] == "auto"
    assert reset["skills"] == ["hook_3s"]


def test_add_agent_from_catalog_once(client, brand):
    url = f"/api/brands/{brand['id']}/team/cgi_designer"
    assert client.post(url).status_code == 201
    assert client.post(url).status_code == 409
    assert client.post(f"/api/brands/{brand['id']}/team/unknown").status_code == 404


def test_rejects_unknown_skill(client, brand):
    response = client.patch(f"/api/brands/{brand['id']}/team/copywriter", json={"skills": ["magic"]})
    assert response.status_code == 422


def test_catalog_explains_when_performance_analyst_is_needed(client):
    agents = {agent["key"]: agent for agent in client.get("/api/catalog").json()["agents"]}
    assert "publikacje" in agents["performance_analyst"]["when_needed"]


OWN = {"name": "Radca prawny", "duty": "Pilnuje, żeby porady nie udawały porady prawnej.", "task": "check",
       "instructions": "Sprawdź, czy materiał nie obiecuje wyniku w sądzie i odsyła do prawnika."}


def test_own_agent_is_added_edited_and_removed(client, brand):
    url = f"/api/brands/{brand['id']}/team"
    added = client.post(url, json=OWN)
    assert added.status_code == 201 and added.json()["agent_key"] == "wlasny-radca-prawny"
    key = added.json()["agent_key"]
    assert "już jest" in client.post(url, json=OWN).json()["detail"]
    assert client.post(url, json={**OWN, "name": "copywriter"}).status_code == 422
    assert client.post(url, json={**OWN, "name": "Inny", "task": "boss"}).status_code == 422

    assert client.patch(f"{url}/{key}", json={"instructions": "krótko"}).status_code == 422
    assert client.patch(f"{url}/{key}", json={"collaboration": "two_proposals"}).status_code == 422
    changed = client.patch(f"{url}/{key}", json={"model": "gpt", "enabled": False, "skills": ["cta"]}).json()
    assert (changed["model"], changed["enabled"], changed["skills"]) == ("gpt", False, ["cta"])
    assert client.post(f"{url}/{key}/reset").status_code == 409

    edited = client.put(f"{url}/{key}", json={**OWN, "name": "Prawnik", "task": "author"}).json()
    assert (edited["name"], edited["task"], edited["agent_key"], edited["skills"]) == ("Prawnik", "author", key, ["cta"])
    assert client.put(f"{url}/copywriter", json=OWN).status_code == 422

    skill = {"name": "Zastrzeżenia", "instructions": "Dopisz zastrzeżenie prawne.", "agents": [key]}
    assert client.post(f"/api/brands/{brand['id']}/skills", json=skill).status_code == 201
    assert client.delete(f"{url}/copywriter").status_code == 409
    assert client.delete(f"{url}/{key}").status_code == 204
    assert key not in {member["agent_key"] for member in client.get(url).json()}


def test_brand_has_a_limit_of_own_agents(client, brand):
    url = f"/api/brands/{brand['id']}/team"
    codes = [client.post(url, json={**OWN, "name": f"Agent {n}"}).status_code for n in range(11)]
    assert codes == [201] * 10 + [422]
