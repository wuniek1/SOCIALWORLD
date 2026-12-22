import io

import pytest
from PIL import Image

from studio.catalog.logo import KEEP_SCORE
from studio.services.logo import Verdict
from tests import fake_claude, fake_media, fake_openai
from tests.test_first_wave import BRIEF, choice_of
from tests.test_first_wave import URL as DRAFTS


def picture(response):
    assert response.status_code == 200, response.text
    return Image.open(io.BytesIO(response.content))


def test_round_offers_different_kinds_judged_as_finished_logos(brand, connect):
    client, url = connect("anthropic", "openai"), f"/api/brands/{brand['id']}/logo"
    assert client.get(url).json()["marks"] == []
    assert client.post(url).status_code == 202
    data = client.get(url).json()
    assert (data["status"], data["error"]) == ("ready", "")
    assert [mark["aside"] for mark in data["marks"]] == [False] * 4 + [True] * 2  # od razu widać najwyżej cztery
    design, review = fake_claude.requests[-2:]
    assert "1. „K” pole" in design["messages"][0]["content"][1]["text"]  # litery nazwy do przerobienia
    assert [part["type"] for part in review["messages"][0]["content"]] == ["image"] * 6 + ["text"]
    assert (review["model"], review["output_config"]) == ("claude-opus-5-6", {"effort": "high"})
    orders = fake_openai.image_calls[-4:]  # logotyp to dwa zlecenia: całość i litera na awatar
    assert sorted(order["size"] for order in orders) == ["1024x1024"] * 3 + ["1536x1024"]
    assert sum(order.get("references", 0) for order in orders) == 2
    purposes = [item["name"] for item in client.get("/api/costs").json()["purposes"]]
    assert {"Logo: projekty znaków", "Logo: obrazy znaków"} <= set(purposes)


def test_with_recraft_claude_writes_the_brief_and_recraft_draws(brand, connect):
    client, url = connect("anthropic", "openai", "recraft"), f"/api/brands/{brand['id']}/logo"
    client.post(f"/api/brands/{brand['id']}/audience", json={"name": "Początkujący", "pains": ["kawa wychodzi kwaśna"]})
    paid = (len(fake_openai.image_calls), len(fake_media.recraft_calls), len(fake_claude.requests))
    assert client.post(url, json={"style": "nie-ma"}).status_code == 422
    client.post(url, json={"style": "hand"})
    data = client.get(url).json()
    assert (data["artist"], data["error"], len(data["styles"])) == ("recraft", "", 4)
    assert [mark["source"] for mark in data["marks"]] == ["Symbol · Recraft"] * 2 + ["Emblemat · Recraft", "Monogram · Recraft"]
    assert all(mark["score"] is None and not mark["aside"] for mark in data["marks"])  # ocenia użytkownik, bez płatnego jurora
    assert (len(fake_openai.image_calls), len(fake_media.recraft_calls), len(fake_claude.requests)) == (
        paid[0], paid[1] + 4, paid[2] + 1)
    assert "Problemy odbiorców: kawa wychodzi kwaśna" in fake_claude.requests[-1]["messages"][0]["content"]
    order = next(call for call in fake_media.recraft_calls[-4:] if "Dudek" in call["prompt"])
    assert (order["model"], order["n"]) == ("recraftv4_1_vector", 1) and "hand-drawn" in order["prompt"]
    assert order["controls"]["colors"] == [{"rgb": [0x1F, 0x3A, 0x2E]}, {"rgb": [0xE0, 0xA8, 0x4B]}]
    assert {"key": "recraft", "name": "Recraft", "spent": 0.32} in client.get("/api/costs").json()["providers"]


def test_brief_in_first_wave_knows_the_character_chosen_by_the_owner(connect):
    client = connect("anthropic", "recraft")
    draft = client.get(f"{DRAFTS}/{client.post(DRAFTS, json=BRIEF).json()['id']}").json()
    client.put(f"{DRAFTS}/{draft['id']}/choice", json={"choice": choice_of(draft)})
    client.post(f"{DRAFTS}/{draft['id']}/logo")
    asked = fake_claude.requests[-1]["messages"][0]["content"]
    assert BRIEF["idea"] in asked and "Charakter: " in asked and "Co wyróżnia: " in asked


def test_recraft_marks_can_be_refined_without_openai(brand, connect):
    client, url = connect("anthropic", "recraft"), f"/api/brands/{brand['id']}/logo"
    client.post(url)
    client.post(f"{url}/refine", json={"mark": client.get(url).json()["marks"][0]["id"], "note": "grubsze linie"})
    changed = client.get(url).json()["marks"][0]
    assert changed["source"].endswith("Claude") and not changed["past"]


def test_round_is_not_started_without_money_for_its_marks(brand, connect, monkeypatch):
    client, url = connect("anthropic", "recraft"), f"/api/brands/{brand['id']}/logo"
    monkeypatch.setitem(fake_media.recraft_balance, "credits", 300)
    asked = len(fake_claude.requests)
    client.post(url)
    data = client.get(url).json()
    assert data["marks"] == [] and data["error"].startswith("Na saldzie API Recraft jest mniej niż 0,32 USD")
    assert len(fake_claude.requests) == asked  # Claude też jeszcze nic nie kosztował


def test_new_round_leaves_older_ones_behind(brand, connect):
    client, url = connect("anthropic"), f"/api/brands/{brand['id']}/logo"
    client.post(url)
    old = client.get(url).json()["marks"]
    client.post(url)
    marks = client.get(url).json()["marks"]
    assert [mark["past"] for mark in marks] == [False] * 3 + [True] * 3
    assert [mark["id"] for mark in marks[3:]] == [mark["id"] for mark in old]
    client.post(f"{url}/refine", json={"mark": old[0]["id"], "note": "grubsze linie"})
    assert [mark["past"] for mark in client.get(url).json()["marks"]] == [False] * 4 + [True] * 3  # poprawka jest na wierzchu


def test_without_openai_claude_draws_alone(brand, connect):
    client, url = connect("anthropic"), f"/api/brands/{brand['id']}/logo"
    before = client.get(url).json()
    client.post(url)
    after = client.get(url).json()
    assert before["artist"] == "claude"
    assert [(mark["source"], mark["whole"]) for mark in after["marks"]] == [
        ("Logotyp · Claude", True), ("Monogram · Claude", False), ("Symbol · Claude", False)]


@pytest.mark.parametrize("scores, order, weak, aside", [
    ({1: 40, 2: 76, 3: 91}, [3, 2, 1], [False, False, True], [False, False, True]),
    ({1: 40, 2: 30, 3: 50}, [3, 1, 2], [True, True, True], [False, False, True]),  # bez faworyta widać dwa najlepsze
    ({1: 0, 2: 30, 3: 90}, [3, 2, 1], [False, True, True], [False, True, True]),  # błąd w nazwie zawsze na końcu
    ({1: 0, 2: 0, 3: 0}, [1, 2, 3], [True, True, True], [False, False, True])])
def test_every_paid_logo_stays_with_its_verdict(brand, connect, monkeypatch, scores, order, weak, aside):
    client, url = connect("anthropic"), f"/api/brands/{brand['id']}/logo"
    monkeypatch.setattr(fake_claude, "scores", scores)
    client.post(url)
    data = client.get(url).json()
    assert data["error"] == ""
    assert [(mark["title"], mark["reason"], mark["score"]) for mark in data["marks"]] == [
        (f"Znak {n}", f"Uwaga {n}.", scores[n]) for n in order]
    assert ([mark["weak"] for mark in data["marks"]], [mark["aside"] for mark in data["marks"]]) == (weak, aside)
    client.post(url)
    design = fake_claude.requests[-2]["messages"][0]["content"][1]["text"]
    assert "- Znak 3: Uwaga 3." in design  # następna runda zna uwagi jurora


def test_one_weaker_trait_does_not_sink_a_good_logo():
    good = {"number": 1, "brand": 80, "original": 80, "mature": 78, "craft": 75, "small": 60, "reason": "Dobre."}
    assert Verdict(**good).score >= KEEP_SCORE > Verdict(**{**good, "original": 40}).score  # ogólnik nadal odpada


def test_shaded_image_is_refused_instead_of_a_messy_vector(brand, connect, monkeypatch):
    monkeypatch.setattr(fake_openai, "logo_shaded", True)
    client, url = connect("anthropic", "openai"), f"/api/brands/{brand['id']}/logo"
    client.post(url)
    data = client.get(url).json()
    assert len(data["marks"]) == 3 and data["error"].startswith("Nie powstały 3 z 3 pomysłów na logo.")


@pytest.mark.parametrize("title", ["Znak 1", "Znak 3", "Postać wordmark", "Postać symbol"])
def test_refined_logo_is_added_and_the_original_stays(brand, connect, title):
    client, url = connect("anthropic", "openai"), f"/api/brands/{brand['id']}/logo"
    client.post(url)
    mark = next(mark for mark in client.get(url).json()["marks"] if mark["title"] == title)
    assert client.post(f"{url}/refine", json={"mark": mark["id"], "note": "  "}).status_code == 422
    client.post(f"{url}/refine", json={"mark": mark["id"], "note": "mniejsze słońce"})
    data = client.get(url).json()
    changed = data["marks"][0]
    assert len(data["marks"]) == 7 and data["error"] == "" and changed["idea"] == "Poprawka: mniejsze słońce"
    assert (changed["source"], changed["whole"], changed["score"]) == (mark["source"], mark["whole"], None)
    assert mark["id"] in [item["id"] for item in data["marks"]]


def test_lettering_drawn_for_another_name_is_not_used(brand, connect, brand_payload):
    client, base = connect("anthropic"), f"/api/brands/{brand['id']}"
    client.post(f"{base}/logo")
    look = {"mark": client.get(f"{base}/logo").json()["marks"][0]["id"]}
    before = picture(client.get(f"{base}/logo/preview/main", params=look))
    client.put(base, json={**brand_payload, "name": "Inna Nazwa"})
    after = picture(client.get(f"{base}/logo/preview/main", params=look))
    assert before.size != after.size  # nowa nazwa wraca do fontu marki, ze znakiem obok


def test_chosen_logo_replaces_branding_files_and_upload_removes_its_vector(brand, connect):
    client, url = connect("anthropic"), f"/api/brands/{brand['id']}/logo"
    client.post(url)
    mark = client.get(url).json()["marks"][0]["id"]
    for kind in ("main", "dark", "icon", "graphic"):
        assert picture(client.get(f"{url}/preview/{kind}", params={"mark": mark, "layout": "above"})).width > 0
    assert client.put(url, json={"mark": "nie-ma"}).status_code == 409
    saved = client.put(url, json={"mark": mark, "layout": "above"}).json()
    assert all(logo["present"] and logo["vector"] for logo in saved["logos"])
    svg = client.get(f"{url}/files/main.svg")
    assert svg.headers["content-type"].startswith("image/svg") and "#1F3A2E" in svg.text and "#ff0000" not in svg.text
    icon = picture(client.get(f"/api/brands/{brand['id']}/branding/logos/icon"))
    assert icon.getpixel((512, 30)) == (0x1F, 0x3A, 0x2E, 255) and icon.getpixel((2, 2))[3] == 0

    buffer = io.BytesIO()
    Image.new("RGB", (50, 50)).save(buffer, "PNG")
    client.put(f"/api/brands/{brand['id']}/branding/logos/main", files={"file": ("logo.png", buffer.getvalue())})
    assert client.get(f"{url}/files/main.svg").status_code == 404


def test_logo_from_first_wave_moves_to_the_brand_with_its_cost(connect):
    client = connect("anthropic")
    draft = client.get(f"{DRAFTS}/{client.post(DRAFTS, json=BRIEF).json()['id']}").json()
    url = f"{DRAFTS}/{draft['id']}/logo"
    assert client.post(url).status_code == 409  # jeszcze bez nazwy
    choice = choice_of(draft)
    client.put(f"{DRAFTS}/{draft['id']}/choice", json={"choice": choice})
    client.post(url)
    mark = client.get(url).json()["marks"][0]["id"]
    cost = client.get(f"{DRAFTS}/{draft['id']}").json()["cost_usd"]
    assert cost > draft["cost_usd"]
    created = client.post(f"{DRAFTS}/{draft['id']}/create", json={"choice": {**choice, "mark": mark}, "crew": {}})
    base = f"/api/brands/{created.json()['brand_id']}"
    assert len(client.get(f"{base}/logo").json()["marks"]) == 3
    assert client.get("/api/costs").json()["brands"][0]["spent"] == pytest.approx(cost, abs=1e-3)
    assert client.get(f"{base}/logo/files/icon.svg").status_code == 200


def test_discarded_draft_keeps_the_cost_of_its_logo(connect):
    client = connect("anthropic")
    draft = client.get(f"{DRAFTS}/{client.post(DRAFTS, json=BRIEF).json()['id']}").json()
    client.put(f"{DRAFTS}/{draft['id']}/choice", json={"choice": choice_of(draft)})
    client.post(f"{DRAFTS}/{draft['id']}/logo")
    before = client.get("/api/costs").json()["total"]
    client.delete(f"{DRAFTS}/{draft['id']}")
    assert client.get("/api/costs").json()["total"] == pytest.approx(before)


def test_brand_shows_its_mark_or_a_readable_wide_logo(brand, connect):
    client, base = connect("anthropic"), f"/api/brands/{brand['id']}"

    def upload(kind, size):
        buffer = io.BytesIO()
        Image.new("RGB", size, "red").save(buffer, "PNG")
        client.put(f"{base}/branding/logos/{kind}", files={"file": ("logo.png", buffer.getvalue())})
        logo = client.get(base).json()["logo"]
        assert client.get("/api/welcome").json()["brands"][0]["logo"] == logo
        return (logo["kind"], logo["whole"]) if logo else None

    assert brand["logo"] is None
    assert upload("main", (900, 90)) is None  # za szerokie na menu
    assert upload("main", (600, 200)) == ("main", True)
    assert upload("main", (200, 200)) == ("main", False)
    client.put(f"{base}/logo", json={})
    assert client.get(base).json()["logo"]["kind"] == "icon"
    assert upload("main", (600, 200)) == ("main", True)  # sygnet z kreatora nie pasuje już do wgranego logo
    assert upload("icon", (200, 200)) == ("icon", False)
