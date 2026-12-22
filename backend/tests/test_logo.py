import io

import pytest
from PIL import Image

from tests import fake_claude, fake_openai
from tests.test_first_wave import BRIEF, choice_of
from tests.test_first_wave import URL as DRAFTS


def picture(response):
    assert response.status_code == 200, response.text
    return Image.open(io.BytesIO(response.content))


def test_round_mixes_drawn_and_traced_marks_and_counts_cost(brand, connect):
    client, url = connect("anthropic", "openai"), f"/api/brands/{brand['id']}/logo"
    assert client.get(url).json()["marks"] == []
    assert client.post(url).status_code == 202
    data = client.get(url).json()
    assert (data["status"], data["error"]) == ("ready", "")
    assert sorted(mark["source"] for mark in data["marks"]) == ["ChatGPT, obraz"] * 3 + ["Claude"] * 3
    review = next(body for body in reversed(fake_claude.requests) if body["tools"][0]["name"] == "popraw_znaki")
    assert [part["type"] for part in review["messages"][0]["content"]] == ["image"] * 3 + ["text"]  # Grafik ogląda swoje znaki
    purposes = [item["name"] for item in client.get("/api/costs").json()["purposes"]]
    assert {"Logo: projekty znaków", "Logo: znaki z ChatGPT"} <= set(purposes)


def test_without_openai_claude_draws_alone(brand, connect):
    client, url = connect("anthropic"), f"/api/brands/{brand['id']}/logo"
    before = client.get(url).json()
    client.post(url)
    after = client.get(url).json()
    assert before["painter"] is False and [mark["source"] for mark in after["marks"]] == ["Claude"] * 3


def test_shaded_image_is_refused_instead_of_a_messy_vector(brand, connect, monkeypatch):
    monkeypatch.setattr(fake_openai, "logo_shaded", True)
    client, url = connect("anthropic", "openai"), f"/api/brands/{brand['id']}/logo"
    client.post(url)
    data = client.get(url).json()
    assert len(data["marks"]) == 3 and data["error"].startswith("Nie powstały 3 z 3 znaków z ChatGPT.")


@pytest.mark.parametrize("source", ["Claude", "ChatGPT, obraz"])
def test_refined_mark_is_added_and_the_original_stays(brand, connect, source):
    client, url = connect("anthropic", "openai"), f"/api/brands/{brand['id']}/logo"
    client.post(url)
    mark = next(mark for mark in client.get(url).json()["marks"] if mark["source"] == source)
    assert client.post(f"{url}/refine", json={"mark": mark["id"], "note": "  "}).status_code == 422
    client.post(f"{url}/refine", json={"mark": mark["id"], "note": "mniejsze słońce"})
    marks = client.get(url).json()["marks"]
    assert len(marks) == 7 and marks[0]["idea"] == "Poprawka: mniejsze słońce" and marks[0]["source"] == source
    assert mark["id"] in [item["id"] for item in marks]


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
