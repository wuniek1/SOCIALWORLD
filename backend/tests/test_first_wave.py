import io

import pytest
from PIL import Image, ImageFont
from sqlmodel import Session

from studio.catalog.fonts import FONTS, font_file
from studio.models import BrandDraft
from studio.services import colors, first_wave
from studio.services.claude import ClaudeClient, ClaudeError
from tests import fake_claude

URL = "/api/first-wave"
BRIEF = {"idea": "Palarnia kawy, która uczy parzyć w domu.", "feelings": ["close", "bold"]}


@pytest.fixture
def draft(connect):
    client = connect("anthropic")
    created = client.post(URL, json=BRIEF).json()
    return client.get(f"{URL}/{created['id']}").json()


def choice_of(draft, name="Ziarnik", **changes):
    direction, proposals = draft["proposals"]["directions"][0], draft["proposals"]
    return {
        "brand": {"name": name, "niche": direction["niche"], "audience": direction["audience"], "tone": direction["tone"],
                  "voice_do": "\n".join(direction["voice_do"]), "voice_avoid": "\n".join(direction["voice_avoid"]),
                  "colors": {key: direction[key] for key in ("primary", "secondary", "accent")},
                  "formats": proposals["formats"], "platforms": proposals["platforms"]},
        **{key: direction[key] for key in ("tagline", "heading_font", "body_font", "graphic_layout", "caption_style",
                                           "motion_style", "style_note")}, **changes}


def test_answers_become_three_directions_and_names(client, draft):
    assert (draft["status"], draft["researched"]) == ("ready", True)
    assert client.get("/api/brands").json() == []  # marka powstaje dopiero po zatwierdzeniu
    proposals = draft["proposals"]
    assert len(proposals["directions"]) == 3 and proposals["names"][0]["name"] == "Ziarnik"
    assert proposals["formats"] == ["graphics", "short_video"] and proposals["platforms"] == ["instagram", "tiktok"]
    first = proposals["directions"][0]
    assert (first["tone"], first["heading_font"], first["graphic_layout"]) == ("direct", "Fraunces", "editorial")
    assert colors.contrast(first["primary"], "#FFFFFF") >= 4.5 and colors.contrast(first["primary"], first["secondary"]) >= 4.5
    assert [trend["url"] for trend in proposals["trends"]] == ["https://www.instagram.com/kawa.mistrz/"]
    assert draft["cost_usd"] > 0


def test_draft_can_be_resumed_and_discarded_but_its_cost_stays(client, draft):
    client.put(f"{URL}/{draft['id']}/choice", json={"choice": {"brand": {"name": "Mielone"}}})
    assert [item["title"] for item in client.get(URL).json()] == ["Mielone"]
    before = client.get("/api/costs").json()
    assert before["total"] == pytest.approx(draft["cost_usd"], abs=1e-4) and before["brands"] == []
    assert "First Wave: research" in [item["name"] for item in before["purposes"]]
    assert client.delete(f"{URL}/{draft['id']}").status_code == 204
    assert client.get(URL).json() == [] and client.get(f"{URL}/{draft['id']}").status_code == 404
    assert client.get("/api/costs").json()["total"] == before["total"]


def test_other_direction_drops_the_crew_prepared_for_the_previous_one(client, draft):
    path = f"{URL}/{draft['id']}/choice"
    client.put(path, json={"choice": {"direction": 0}})
    client.post(f"{URL}/{draft['id']}/crew", json=choice_of(draft))
    assert client.put(path, json={"choice": {"direction": 0, "step": 4}}).json()["crew"]
    assert client.put(path, json={"choice": {"direction": 1}}).json()["crew"] is None


def test_new_names_come_first_and_do_not_repeat(client, draft):
    client.post(f"{URL}/{draft['id']}/names")
    names = [item["name"] for item in client.get(f"{URL}/{draft['id']}").json()["proposals"]["names"]]
    assert names == ["Zaparz", "Kubek", "Cicha Para", "Ziarnik", "Poranna Para", "Mielone", "Druga Kawa"]


def test_same_answers_reuse_research_and_changed_ones_do_not(client, draft):
    def searches():
        return sum(row["purpose"] == "first_wave_research" for row in _usage(client, draft["id"]))

    client.post(f"{URL}/{draft['id']}/directions", json=BRIEF)
    assert searches() == 1
    client.post(f"{URL}/{draft['id']}/directions", json={**BRIEF, "audience": "Studenci"})
    assert searches() == 2


def test_crew_is_set_up_with_what_the_owner_said(connect):
    client = connect("anthropic")
    created = client.post(URL, json={**BRIEF, "edge": "Proporcje na każdej paczce"}).json()
    assert "Słabość:" in fake_claude.requests[-1]["messages"][0]["content"]
    draft = client.get(f"{URL}/{created['id']}").json()
    client.put(f"{URL}/{draft['id']}/choice", json={"choice": choice_of(draft)})
    client.post(f"{URL}/{draft['id']}/crew", json=choice_of(draft))
    prompt = fake_claude.requests[-1]["messages"][0]["content"]
    assert "Co wyróżnia: Proporcje na każdej paczce" in prompt and "Charakter: Bliska, Odważna" in prompt


def _usage(client, draft_id):
    with Session(client.app.state.engine) as session:
        return session.get(BrandDraft, draft_id).usage


def test_approved_choice_becomes_a_complete_brand(client, draft):
    choice = choice_of(draft)
    client.put(f"{URL}/{draft['id']}/choice", json={"choice": {**choice, "direction": 0, "step": 4}})
    client.post(f"{URL}/{draft['id']}/crew", json=choice)
    ready = client.get(f"{URL}/{draft['id']}").json()
    crew = ready["crew"]
    assert (ready["choice"]["direction"], ready["choice"]["step"]) == (0, 4)  # ekran wraca w to samo miejsce
    assert [note["agent"] for note in crew["agents"]] == ["copywriter", "scriptwriter", "brand_guardian"]
    assert crew["agents"][0]["skills"] == ["hook_3s"]  # hashtagi nie są dla Copywritera
    crew["rules"] = crew["rules"][1:]  # użytkownik odrzucił pierwszą zasadę

    brand_id = client.post(f"{URL}/{draft['id']}/create", json={"choice": choice, "crew": crew}).json()["brand_id"]
    base = f"/api/brands/{brand_id}"
    brand = client.get(base).json()
    assert brand["name"] == "Ziarnik" and brand["colors"]["primary"] == choice["brand"]["colors"]["primary"]
    look = client.get(f"{base}/branding").json()
    assert [font["name"] for font in look["fonts"]] == ["Fraunces", "Inter"]
    assert look["graphic_layout"] == "editorial" and look["style"]["note"].startswith("Poranne światło")
    assert all(logo["present"] for logo in look["logos"])
    team = {member["agent_key"]: member for member in client.get(f"{base}/team").json()}
    assert "cgi_designer" not in team and team["editor"]["instructions"] is None
    assert team["copywriter"]["instructions"].endswith("W tej marce: Każdy opis zaczynaj od jednej czynności przy ekspresie.")
    assert team["scriptwriter"]["skills"] == ["hook_3s", "storytelling", "wlasny-kawa-w-minute"]
    memory = [entry["text"] for entry in client.get(f"{base}/memory").json()]
    assert "Hasło marki: Lepsza kawa jutro rano" in memory and "Tak: Mówimy na Ty" in memory
    assert "Nie obiecujemy, że kawa leczy." not in memory
    segments = client.get(f"{base}/audience").json()
    assert (segments[0]["name"], segments[0]["age_min"], segments[0]["age_max"]) == ("Domowi bariści", 25, 45)
    assert client.get(f"{base}/topics/settings").json()["focus"].startswith("Parzenie kawy")

    summary = client.get("/api/costs").json()
    assert summary["brands"][0]["spent"] == pytest.approx(ready["cost_usd"], abs=1e-4) == summary["total"]
    assert client.post(f"{URL}/{draft['id']}/create", json={"choice": choice}).status_code == 404  # szkic już zużyty


def test_brand_can_start_without_crew_proposal_but_not_with_a_taken_name(client, draft, brand):
    taken = client.post(f"{URL}/{draft['id']}/create", json={"choice": choice_of(draft, brand["name"])})
    assert taken.status_code == 409 and "Zmień nazwę" in taken.json()["detail"]
    created = client.post(f"{URL}/{draft['id']}/create", json={"choice": choice_of(draft)}).json()
    team = client.get(f"/api/brands/{created['brand_id']}/team").json()
    assert team and all(member["instructions"] is None for member in team)
    logos = client.get(f"/api/brands/{created['brand_id']}/branding").json()["logos"]
    assert all(logo["present"] for logo in logos)  # bez znaku logo to sama nazwa


def test_own_name_is_kept_and_not_replaced(connect):
    client = connect("anthropic")
    client.post(URL, json={**BRIEF, "name": "Moja Kawa"})
    assert "marka nazywa się „Moja Kawa”" in fake_claude.requests[-1]["messages"][0]["content"]


def test_failed_research_does_not_stop_the_work(connect, monkeypatch):
    def offline(*_args, **_kwargs):
        raise ClaudeError("Wyszukiwanie jest wyłączone.")

    client = connect("anthropic")
    monkeypatch.setattr(ClaudeClient, "complete", offline)
    draft = client.get(f"{URL}/{client.post(URL, json=BRIEF).json()['id']}").json()
    assert (draft["status"], draft["researched"], draft["proposals"]["trends"]) == ("ready", False, [])


def test_failure_is_shown_and_can_be_retried(connect, monkeypatch):
    client = connect("anthropic")
    working = first_wave.STAGES["directions"]
    monkeypatch.setitem(first_wave.STAGES, "directions", lambda *_: 1 / 0)
    draft = client.get(f"{URL}/{client.post(URL, json=BRIEF).json()['id']}").json()
    assert draft["status"] == "failed" and draft["error"]
    monkeypatch.setitem(first_wave.STAGES, "directions", working)
    client.post(f"{URL}/{draft['id']}/directions", json=BRIEF)
    assert client.get(f"{URL}/{draft['id']}").json()["status"] == "ready"


def test_work_in_progress_blocks_a_second_order(client, draft):
    with Session(client.app.state.engine) as session:
        row = session.get(BrandDraft, draft["id"])
        row.status = "working"
        session.add(row)
        session.commit()
    assert client.post(f"{URL}/{draft['id']}/names").status_code == 409
    assert client.delete(f"{URL}/{draft['id']}").status_code == 409


def test_start_needs_claude_and_a_real_description(client):
    assert client.post(URL, json=BRIEF).status_code == 409
    assert client.get(URL).json() == []
    assert client.post(URL, json={"idea": "kawa"}).status_code == 422


def test_preview_uses_the_chosen_font(client):
    look = {"primary": "#1F3A2E", "secondary": "#FFF7EC", "accent": "#E0A84B", "layout": "panel", "headline": "Kwaśne espresso?"}
    first, second = (client.get(f"{URL}/preview", params={**look, "font": font}) for font in ("Fraunces", "Oswald"))
    assert Image.open(io.BytesIO(first.content)).size == (540, 675) and first.content != second.content
    assert client.get(f"{URL}/preview", params={**look, "font": "Comic Sans"}).status_code == 422


@pytest.mark.parametrize("name", FONTS)
def test_every_listed_font_has_files_with_polish_letters(client, name):
    for role in ("heading", "body"):
        font = ImageFont.truetype(str(font_file(name, role)), 40)
        missing = bytes(font.getmask("\uffff"))
        assert all(bytes(font.getmask(letter)) != missing for letter in "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")
        assert client.get(f"/api/catalog/fonts/{name}/{role}").status_code == 200


@pytest.mark.parametrize("name", ["Zażółć gęślą jaźń i jeszcze trochę dłuższej nazwy marki", "É"])
def test_wordmark_fits_any_name(client, draft, name):
    created = client.post(f"{URL}/{draft['id']}/create", json={"choice": choice_of(draft, name)}).json()
    logo = client.get(f"/api/brands/{created['brand_id']}/branding/logos/main")
    assert Image.open(io.BytesIO(logo.content)).getbbox() is not None
