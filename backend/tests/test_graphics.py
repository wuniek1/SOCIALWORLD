import io
import zipfile

import pytest
from PIL import Image

from tests import fake_claude, fake_media, fake_openai

SLIDES = [{"headline": "Błąd 1: mielenie", "body": "Za grubo zmielona kawa."},
          {"headline": "Błąd 2: temperatura", "body": "Woda poniżej 90°C."}]


@pytest.fixture
def url(brand):
    return f"/api/brands/{brand['id']}/production"


@pytest.fixture
def ready(connect, url, monkeypatch):
    monkeypatch.setitem(fake_claude.DRAFT, "slides", SLIDES)
    monkeypatch.setattr(fake_openai, "needs_verification", False)
    fake_openai.image_calls.clear()
    client = connect("anthropic", "openai")
    item = client.post(url, json={"title": "Kwaśne espresso", "format": "graphics", "platform": "instagram"}).json()
    return client, item


def picture(client, path) -> Image.Image:
    return Image.open(io.BytesIO(client.get(path).content))


def test_needs_openai(connect, url, monkeypatch):
    monkeypatch.setitem(fake_claude.DRAFT, "slides", SLIDES)
    client = connect("anthropic")
    item = client.post(url, json={"title": "Bez klucza", "format": "graphics", "platform": "instagram"}).json()
    assert "Podłącz OpenAI" in client.post(f"{url}/{item['id']}/images").json()["detail"]


def test_carousel_images_are_composed_in_brand_size(ready, url):
    client, item = ready
    result = client.post(f"{url}/{item['id']}/images")
    assert result.status_code == 202
    images = result.json()["images"]
    assert [(i["index"], i["status"]) for i in images] == [(0, "done"), (1, "done")]
    assert [call["size"] for call in fake_openai.image_calls] == ["1024x1536", "1024x1536"]
    assert fake_openai.image_calls[0]["model"] == "gpt-image-2.5-flare"
    assert images[0]["prompt"] == "Warm coffee scene 1, no text"
    assert picture(client, f"{url}/{item['id']}/images/{images[0]['id']}").size == (1080, 1350)

    assert "references" not in fake_openai.image_calls[0]  # bez wzorców stylu: zwykłe generowanie

    archive = zipfile.ZipFile(io.BytesIO(client.get(f"{url}/{item['id']}/images.zip").content))
    assert archive.namelist() == ["kwasne-espresso-1.png", "kwasne-espresso-2.png"]
    costs = {p["key"]: p["spent"] for p in client.get("/api/costs").json()["purposes"]}
    assert costs["production_image"] == pytest.approx(2 * (60 * 5 + 1600 * 30) / 1_000_000)
    assert "production_art" in costs
    note = client.get("/api/notifications").json()["items"][0]
    assert note["title"] == "Grafiki gotowe: Kwaśne espresso" and note["body"] == "Gotowe: 2 z 2."

    assert "Wszystkie grafiki są gotowe" in client.post(f"{url}/{item['id']}/images").json()["detail"]


def test_text_edit_recomposes_without_new_images(ready, url):
    client, item = ready
    images = client.post(f"{url}/{item['id']}/images").json()["images"]
    before = client.get(f"{url}/{item['id']}/images/{images[1]['id']}").content
    content = {**item["content"], "slides": [SLIDES[0]]}
    edited = client.put(f"{url}/{item['id']}/content", json=content).json()
    assert [i["index"] for i in edited["images"]] == [0]
    assert len(fake_openai.image_calls) == 2
    content = {**content, "slides": [{"headline": "Zupełnie nowy nagłówek", "body": ""}]}
    client.put(f"{url}/{item['id']}/content", json=content)
    assert client.get(f"{url}/{item['id']}/images/{images[0]['id']}").content != before
    assert len(fake_openai.image_calls) == 2


def test_single_image_again_and_missing_ones_only(ready, url):
    client, item = ready
    images = client.post(f"{url}/{item['id']}/images").json()["images"]
    again = client.post(f"{url}/{item['id']}/images/{images[1]['id']}/again").json()["images"]
    assert len(fake_openai.image_calls) == 3 and again[1]["status"] == "done"
    folder = client.app.state.settings.data_dir / "brands" / item["brand_id"] / "production" / str(item["id"])
    assert len(list(folder.glob("*.png"))) == 4  # stare pliki ponownie wygenerowanej grafiki są usunięte


def test_youtube_thumbnail_is_landscape(connect, url, monkeypatch):
    monkeypatch.setattr(fake_openai, "needs_verification", False)
    fake_openai.image_calls.clear()
    client = connect("anthropic", "openai")
    item = client.post(url, json={"title": "Film", "format": "long_video", "platform": "youtube"}).json()
    images = client.post(f"{url}/{item['id']}/images").json()["images"]
    assert len(images) == 1 and fake_openai.image_calls[0]["size"] == "1536x1024"
    assert picture(client, f"{url}/{item['id']}/images/{images[0]['id']}").size == (1280, 720)


def test_verification_error_is_explained(ready, url, monkeypatch):
    client, item = ready
    monkeypatch.setattr(fake_openai, "needs_verification", True)
    images = client.post(f"{url}/{item['id']}/images").json()["images"]
    assert all(i["status"] == "failed" and "weryfikacji organizacji" in i["error"] for i in images)
    assert client.get("/api/notifications").json()["items"][0]["title"].startswith("Część grafik nie powstała")


def test_deleting_project_removes_images(ready, url):
    client, item = ready
    client.post(f"{url}/{item['id']}/images")
    folder = client.app.state.settings.data_dir / "brands" / item["brand_id"] / "production" / str(item["id"])
    assert folder.exists()
    assert client.delete(f"{url}/{item['id']}").status_code == 204
    assert not folder.exists()


def test_brand_style_references_guide_backgrounds(ready, url, brand):
    client, item = ready
    for _ in range(5):
        client.post(f"/api/brands/{brand['id']}/branding/style-images",
                    files={"file": ("wzor.png", fake_media.photo(), "image/png")})
    client.post(f"{url}/{item['id']}/images")
    assert [call["references"] for call in fake_openai.image_calls] == [4, 4]  # najwyżej 4 wzorce na obraz
    assert fake_openai.image_calls[0]["prompt"].startswith("The attached images are brand style references only.")



def test_visual_review_of_graphics_and_fix_with_new_prompt(ready, url):
    client, item = ready
    images = client.post(f"{url}/{item['id']}/images").json()["images"]
    fake_openai.vision.clear()
    review = client.post(f"{url}/{item['id']}/review/graphics").json()["reviews"]["graphics"]
    assert review["score"] == 72 and fake_openai.vision[0]["images"] == 2
    assert "Grafika 2: tekst „Błąd 2: temperatura”" in fake_openai.vision[0]["prompt"]

    asked = len(fake_claude.requests)
    fixed = client.post(f"{url}/{item['id']}/images/{images[1]['id']}/again",
                        json={"prompt": review["issues"][0]["prompt"]}).json()
    assert fixed["images"][1]["prompt"] == "Dark moody espresso bar, low key light, empty lower third"
    assert fake_openai.image_calls[-1]["prompt"] == "Dark moody espresso bar, low key light, empty lower third"
    assert len(fake_claude.requests) == asked  # bez nowego opisu od Grafika
    assert fixed["reviews"]["graphics"]["outdated"] is True
