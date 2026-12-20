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
