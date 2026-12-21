import io
import zipfile

from sqlmodel import Session

from studio.catalog.agents import AGENTS_BY_KEY
from studio.catalog.skills import SKILLS_BY_KEY
from studio.models import Brand
from studio.services.prompts import system_prompt


def prompt_for(client, brand_id, agent="copywriter"):
    with Session(client.app.state.engine) as session:
        return system_prompt(session, session.get(Brand, brand_id), agent)


def test_agent_instructions_override_and_reset(client, brand):
    url = f"/api/brands/{brand['id']}/team/copywriter"
    member = client.patch(url, json={"instructions": "  Piszesz krótko, jak ojciec do ojca.  "}).json()
    assert member["instructions"] == "Piszesz krótko, jak ojciec do ojca."
    assert "Piszesz krótko, jak ojciec do ojca." in prompt_for(client, brand["id"])

    default = AGENTS_BY_KEY["copywriter"].instructions
    assert client.patch(url, json={"instructions": default}).json()["instructions"] is None
    client.patch(url, json={"instructions": "Inna"})
    assert client.patch(url, json={"instructions": ""}).json()["instructions"] is None
    client.patch(url, json={"instructions": "Inna"})
    assert client.post(f"{url}/reset").json()["instructions"] is None


def test_catalog_skill_instructions_per_brand(client, brand):
    url = f"/api/brands/{brand['id']}/skills"
    skill = "hook_3s"
    client.patch(f"/api/brands/{brand['id']}/team/copywriter", json={"skills": [skill]})
    listing = client.put(f"{url}/{skill}/instructions", json={"instructions": "Hak zawsze pytaniem do taty."}).json()
    row = next(s for s in listing if s["key"] == skill)
    assert row["changed"] is True and row["default_instructions"] == SKILLS_BY_KEY[skill].instructions
    assert "Hak zawsze pytaniem do taty." in prompt_for(client, brand["id"])

    listing = client.put(f"{url}/{skill}/instructions", json={"instructions": None}).json()
    assert next(s for s in listing if s["key"] == skill)["changed"] is False
    assert client.put(f"{url}/nieznany/instructions", json={"instructions": "x"}).status_code == 404


def test_custom_skill_lifecycle(client, brand):
    url = f"/api/brands/{brand['id']}/skills"
    team = f"/api/brands/{brand['id']}/team"
    body = {"name": "Redaktor Superdady", "summary": "Scenariusze rolek", "instructions": "Pisz scenariusze z hakiem i CTA.",
            "agents": ["copywriter"]}
    listing = client.post(url, json=body).json()
    own = [s for s in listing if s["custom"]]
    assert [s["key"] for s in own] == ["wlasny-redaktor-superdady"]
    members = {m["agent_key"]: m for m in client.get(team).json()}
    assert "wlasny-redaktor-superdady" in members["copywriter"]["skills"]
    assert "Redaktor Superdady: Pisz scenariusze z hakiem i CTA." in prompt_for(client, brand["id"])

    second = client.post(url, json={**body, "agents": []}).json()
    assert [s["key"] for s in second if s["custom"]] == ["wlasny-redaktor-superdady", "wlasny-redaktor-superdady-2"]
    assert client.post(url, json={**body, "agents": ["nikt"]}).status_code == 422

    client.put(f"{url}/wlasny-redaktor-superdady", json={**body, "instructions": "Nowa treść skilla.", "agents": []})
    members = {m["agent_key"]: m for m in client.get(team).json()}
    assert "wlasny-redaktor-superdady" not in members["copywriter"]["skills"]
    client.patch(f"{team}/copywriter", json={"skills": ["wlasny-redaktor-superdady"]})

    client.delete(f"{url}/wlasny-redaktor-superdady")
    members = {m["agent_key"]: m for m in client.get(team).json()}
    assert members["copywriter"]["skills"] == []
    assert client.delete(f"{url}/hook_3s").status_code == 404


def test_skills_travel_with_the_brand(client, brand):
    base = f"/api/brands/{brand['id']}"
    client.post(f"{base}/skills", json={"name": "Projektant", "instructions": "Brief wizualny 9:16.", "agents": ["copywriter"]})
    client.put(f"{base}/skills/cta/instructions", json={"instructions": "CTA: zapisz rolkę."})
    client.patch(f"{base}/team/copywriter", json={"instructions": "Własna instrukcja."})
    content = client.get(f"{base}/export").content
    created = client.post("/api/import", files={"file": ("m.zip", content, "application/zip")}).json()
    new = f"/api/brands/{created['brand_id']}"
    listing = {s["key"]: s for s in client.get(f"{new}/skills").json()}
    assert listing["wlasny-projektant"]["instructions"] == "Brief wizualny 9:16."
    assert listing["cta"]["instructions"] == "CTA: zapisz rolkę."
    copywriter = next(m for m in client.get(f"{new}/team").json() if m["agent_key"] == "copywriter")
    assert copywriter["instructions"] == "Własna instrukcja." and "wlasny-projektant" in copywriter["skills"]
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        assert b"wlasny-projektant" in archive.read("brand.json")


def test_transfer_brings_own_skills(client):
    answer = """{"format": "ai-brand-studio/brand", "brand": {"name": "Superdady", "niche": "Wsparcie ojców",
      "platforms": ["instagram"], "formats": ["short_video"]},
      "skills": [{"key": "redaktor", "name": "Redaktor Superdady", "instructions": "Pisze scenariusze rolek."},
                 {"key": "wlasny-x", "name": "", "instructions": "bez nazwy"}],
      "team": [{"key": "copywriter", "skills": ["redaktor", "cta"]}]}"""
    preview = client.post("/api/transfer/preview", json={"text": answer}).json()
    assert preview["summary"]["skills"] == ["Redaktor Superdady"]
    assert any("bez nazwy" in note for note in preview["notes"])
    created = client.post("/api/transfer", json={"text": answer}).json()
    member = client.get(f"/api/brands/{created['brand_id']}/team").json()[0]
    assert member["skills"] == ["wlasny-redaktor-superdady", "cta"]
