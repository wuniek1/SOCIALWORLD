import pytest
from sqlmodel import Session

from studio.models import ProductionItem
from studio.services.production import draft_prompt
from tests import fake_claude


@pytest.fixture
def url(brand):
    return f"/api/brands/{brand['id']}/audience"


SEGMENT = {"name": "Młodzi tatusiowie", "persona": "Ojciec pierwszego dziecka.", "age_min": 25, "age_max": 35,
           "genders": ["mężczyźni"], "locations": ["Warszawa", "Kraków"], "interests": "rodzicielstwo, kawa",
           "pains": ["brak czasu"], "platforms": ["instagram"], "angles": ["szybkie triki"],
           "exclusions": ["poniżej 18 lat"], "priority": 1}


def test_segments_crud_and_targeting(client, url):
    assert client.post(url, json={**SEGMENT, "age_min": 40}).status_code == 422
    segments = client.post(url, json=SEGMENT).json()
    segment = segments[0]
    assert segment["interests"] == ["rodzicielstwo", "kawa"] and segment["source"] == "user"
    meta = segment["targeting"]["meta"]
    assert meta["Wiek"] == "25–35" and meta["Lokalizacje"] == "Warszawa, Kraków"
    assert meta["Umiejscowienia"].startswith("Reels") and segment["targeting"]["tiktok"]["Wykluczenia"] == ["poniżej 18 lat"]
    updated = client.put(f"{url}/{segment['id']}", json={**SEGMENT, "name": "Tatusiowie 25–35"}).json()
    assert updated[0]["name"] == "Tatusiowie 25–35"
    assert client.delete(f"{url}/{segment['id']}").json() == []


def test_strategist_proposes_segments_to_accept(connect, url):
    client = connect("anthropic")
    fake_claude.requests.clear()
    proposed = client.post(f"{url}/propose").json()
    assert [(s["name"], s["status"], s["source"]) for s in proposed] == [
        ("Młodzi tatusiowie", "proposed", "agent"), ("Kawowi pasjonaci", "proposed", "agent")]
    assert (proposed[0]["age_min"], proposed[0]["age_max"]) == (25, 35)  # odwrócony zakres poprawiony
    assert proposed[0]["interests"] == ["rodzicielstwo", "kawa", "sport"]
    assert "Dane z Analizy" in fake_claude.requests[0]["messages"][0]["content"]
    accepted = client.post(f"{url}/{proposed[0]['id']}/accept").json()
    assert accepted[0]["status"] == "active"
    costs = {p["key"]: p["spent"] for p in client.get("/api/costs").json()["purposes"]}
    assert costs["audience_proposal"] > 0


def test_csv_import_and_export(client, url):
    csv = ("nazwa;persona;wiek_od;wiek_do;zainteresowania;priorytet\n"
           "Studenci;Mało pieniędzy, dużo kawy;19;24;kawa, nauka;2\n"
           ";bez nazwy;;;;\n").encode()
    result = client.post(f"{url}/import", files={"file": ("segmenty.csv", csv, "text/csv")}).json()
    assert result["added"] == 1 and result["notes"][0].startswith("Wiersz 3")
    assert result["segments"][0]["interests"] == ["kawa", "nauka"] and result["segments"][0]["source"] == "import"
    bad = client.post(f"{url}/import", files={"file": ("x.csv", b"kolumna\n1\n", "text/csv")})
    assert bad.status_code == 422 and "nazwa" in bad.json()["detail"]
    exported = client.get(f"{url}/export.csv")
    assert exported.headers["content-type"].startswith("text/csv")
    assert "Studenci" in exported.text and exported.text.lstrip("\ufeff").startswith("nazwa;persona")


def test_projects_are_written_for_a_segment(connect, url, brand):
    client = connect("anthropic")
    segment = client.post(url, json=SEGMENT).json()[0]
    production = f"/api/brands/{brand['id']}/production"
    assert client.post(production, json={"title": "Kawa dla taty", "format": "graphics", "platform": "instagram",
                                         "segment_id": 999}).status_code == 409
    item = client.post(production, json={"title": "Kawa dla taty", "format": "graphics", "platform": "instagram",
                                         "segment_id": segment["id"]}).json()
    with Session(client.app.state.engine) as session:
        prompt = draft_prompt(session, session.get(ProductionItem, item["id"]))
    assert "Piszesz dla tego segmentu" in prompt and "Odbiorca: Młodzi tatusiowie" in prompt
    client.delete(f"{url}/{segment['id']}")
    with Session(client.app.state.engine) as session:
        assert session.get(ProductionItem, item["id"]).segment_id is None


def test_partners_pipeline_fit_and_csv(connect, url, brand):
    from studio.models import CompetitorCandidate

    client = connect("anthropic")
    segment = client.post(url, json=SEGMENT).json()[0]
    partners = f"{url}/partners"
    assert client.post(partners, json={"name": "Ola", "email": "nie-email"}).status_code == 422
    data = client.post(partners, json={"name": "Barista Ola", "kind": "Twórca", "platform": "TikTok",
                                       "url": "https://www.tiktok.com/@barista.ola", "followers": "12 500",
                                       "stage": "Kontakt", "email": "ola@example.com"}).json()
    partner = data["partners"][0]
    assert (partner["kind"], partner["platform"], partner["followers"], partner["stage"]) == \
        ("creator", "tiktok", 12500, "contacted")
    assert data["stages"]["active"] == "Współpraca"

    assessed = client.post(f"{partners}/{partner['id']}/assess").json()["partners"][0]
    assert assessed["fit_score"] == 82 and assessed["segment_ids"] == [segment["id"]]
    assert assessed["ideas"] == ["Wspólna rolka o porannej kawie", "Recenzja młynka"]
    costs = {p["key"]: p["spent"] for p in client.get("/api/costs").json()["purposes"]}
    assert costs["partner_fit"] > 0

    moved = client.put(f"{partners}/{partner['id']}", json={**{k: partner[k] for k in ("name", "kind", "platform", "url")},
                                                            "stage": "talks", "segment_ids": [segment["id"], 999]}).json()
    assert moved["partners"][0]["stage"] == "talks" and moved["partners"][0]["segment_ids"] == [segment["id"]]
    client.delete(f"{url}/{segment['id']}")
    assert client.get(partners).json()["partners"][0]["segment_ids"] == []

    with Session(client.app.state.engine) as session:
        session.add(CompetitorCandidate(brand_id=brand["id"], platform="instagram", external_id="kawa", title="Kawa Mistrz",
                                        url="https://www.instagram.com/kawa.mistrz/", followers=40000, source="apify",
                                        content_types=["rolki"], reason="Podobni odbiorcy"))
        session.commit()
    listing = client.get(partners).json()
    candidate = listing["candidates"][0]
    added = client.post(f"{partners}/from-candidates", json={"candidate_ids": [candidate["id"]]}).json()
    assert {p["name"] for p in added["partners"]} == {"Barista Ola", "Kawa Mistrz"} and added["candidates"] == []

    csv = "nazwa;rodzaj;serwis;obserwujacy;etap\nKawowe Media;Media;youtube;1000;Pomysł\nZły;kosmita;;;\n".encode()
    imported = client.post(f"{partners}/import", files={"file": ("p.csv", csv, "text/csv")}).json()
    assert imported["added"] == 1 and imported["notes"][0].startswith("Wiersz 3")
    exported = client.get(f"{partners}/export.csv").text
    assert "Kawowe Media;Media;youtube" in exported and "Rozmowy" in exported
