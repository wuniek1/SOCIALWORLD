import io
import zipfile
from datetime import timedelta

import pytest
from PIL import Image
from sqlmodel import Session

from studio.models import ProductionImage
from studio.services.jobs import STARTED_AT
from tests import fake_claude, fake_media, fake_openai

SLIDES = [{"headline": "Błąd 1: mielenie", "body": "Za grubo zmielona kawa."},
          {"headline": "Błąd 2: temperatura", "body": "Woda poniżej 90°C."}]

STYLE = "35mm photograph, low side window light, fine grain"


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
    assert images[0]["prompt"] == f"Warm coffee scene 1, no text\nStyle: {STYLE}"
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
    fix = f"Dark moody espresso bar, low key light, empty lower third\nStyle: {STYLE}"
    assert fixed["images"][1]["prompt"] == fix  # poprawka zachowuje styl serii
    assert fix in fake_openai.image_calls[-1]["prompt"] and "No text" in fake_openai.image_calls[-1]["prompt"]
    assert len(fake_claude.requests) == asked  # bez nowego opisu od Grafika
    assert fixed["reviews"]["graphics"]["outdated"] is True


def test_brand_layouts_preview_and_recompose_without_new_images(ready, url, brand):
    from studio.catalog.layouts import LAYOUTS

    client, item = ready
    base = f"/api/brands/{brand['id']}/branding"
    view = client.get(base).json()
    assert view["graphic_layout"] == "panel" and [l["key"] for l in view["graphic_layouts"]] == list(LAYOUTS)
    for key in LAYOUTS:
        preview = client.get(f"{base}/layout-preview/{key}")
        assert preview.headers["content-type"] == "image/png"
        assert Image.open(io.BytesIO(preview.content)).size == (540, 675)
    assert client.get(f"{base}/layout-preview/neon").status_code == 404
    assert client.put(f"{base}/layout", json={"style": "neon"}).status_code == 422

    images = client.post(f"{url}/{item['id']}/images").json()["images"]
    before = picture(client, f"{url}/{item['id']}/images/{images[0]['id']}").tobytes()
    assert client.put(f"{base}/layout", json={"style": "statement"}).json()["graphic_layout"] == "statement"
    calls = len(fake_openai.image_calls)
    redone = client.post(f"{url}/{item['id']}/images/recompose").json()["images"]
    after = picture(client, f"{url}/{item['id']}/images/{redone[0]['id']}")
    assert after.size == (1080, 1350) and after.tobytes() != before
    assert len(fake_openai.image_calls) == calls  # nowy układ bez nowych, płatnych obrazów


def test_every_layout_fits_every_size():
    from studio.catalog.layouts import LAYOUTS
    from studio.models import Brand
    from studio.services import graphics

    brand = Brand(id="b", name="Kawa", niche="kawa", colors={"primary": "#F4EDE4", "accent": "#C0392B"})
    buffer = io.BytesIO()
    Image.new("RGB", (1024, 1536), (90, 70, 50)).save(buffer, "PNG")
    long = graphics.Card("Bardzo długi nagłówek " * 6, "Treść " * 60, "10/10")
    for size in [(1080, 1350), (1080, 1920), (1280, 720)]:
        for key in LAYOUTS:
            result = graphics.compose(buffer.getvalue(), size, long, brand, {}, {}, key)
            assert Image.open(io.BytesIO(result)).size == size
    item = type("Item", (), {"title": "T", "content": {}, "direction": {}})()
    prompt = graphics.art_prompt(item, [long], brand, "split", "ink sketch")
    assert "center of the upper half" in prompt and "przepisz go bez zmian: ink sketch" in prompt


def test_free_animation_and_paid_live_background(ready, url, brand, monkeypatch):
    import subprocess

    from studio.services import montage
    from tests import fake_media

    client, item = ready
    images = client.post(f"{url}/{item['id']}/images").json()["images"]
    first = images[0]["id"]
    assert "Podłącz Higgsfield" in client.get(f"{url}/{item['id']}/images/{first}/animate/quote").json()["detail"]

    moved = client.post(f"{url}/{item['id']}/images/{first}/animate", json={}).json()["images"][0]
    assert moved["motion_status"] == "done" and moved["motion"].startswith("ruch-1-")
    video = client.get(f"{url}/{item['id']}/images/{first}/motion")
    assert video.headers["content-type"] == "video/mp4"
    path = client.app.state.settings.data_dir / "ruch.mp4"
    path.write_bytes(video.content)
    info = subprocess.run([montage.ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr
    assert "1080x1350" in info and "Duration: 00:00:06" in info

    client.put("/api/integrations/higgsfield", json={"secret": "hf-id:hf-secret"})
    monkeypatch.setattr(fake_media, "estimate_answer", {"usd": 0.36})
    fake_media.higgsfield_calls.clear()
    assert client.get(f"{url}/{item['id']}/images/{first}/animate/quote").json() == {"usd": 0.36}
    live = client.post(f"{url}/{item['id']}/images/{first}/animate", json={"live": True}).json()["images"][0]
    assert live["motion_status"] == "done" and live["motion_clip"].startswith("zywe-tlo-1-")
    assert [c["model"] for c in fake_media.higgsfield_calls] == ["kling-video/v3.0/std/image-to-video"]
    assert fake_media.higgsfield_calls[0]["body"]["prompt"].startswith("Subtle, slow, natural motion")
    costs = {p["key"]: p["spent"] for p in client.get("/api/costs").json()["purposes"]}
    assert costs["image_motion"] == pytest.approx(0.36)

    # Nowy układ: animacja znika, ale zapisany klip żywego tła służy dalej bez nowego zlecenia.
    client.put(f"/api/brands/{brand['id']}/branding/layout", json={"style": "editorial"})
    redone = client.post(f"{url}/{item['id']}/images/recompose").json()["images"][0]
    assert redone["motion"] == "" and redone["motion_clip"] == live["motion_clip"]
    again = client.post(f"{url}/{item['id']}/images/{first}/animate", json={"live": True}).json()["images"][0]
    assert again["motion_status"] == "done" and len(fake_media.higgsfield_calls) == 1


def test_animation_interrupted_by_closing_studio_can_start_again(ready, url):
    client, item = ready
    first = client.post(f"{url}/{item['id']}/images").json()["images"][0]["id"]
    with Session(client.app.state.engine) as session:
        image = session.get(ProductionImage, first)
        image.motion_status, image.updated_at = "generating", STARTED_AT - timedelta(seconds=1)
        session.add(image)
        session.commit()
    shown = client.get(url).json()["items"][0]["images"][0]
    assert shown["status"] == "done" and shown["motion_status"] == "failed" and "zamknięte" in shown["motion_error"]
    assert client.post(f"{url}/{item['id']}/images/{first}/animate", json={}).json()["images"][0]["motion_status"] == "done"


def test_brand_motion_style(client, brand):
    base = f"/api/brands/{brand['id']}/branding"
    view = client.get(base).json()
    assert view["motion_style"] == "calm" and [m["key"] for m in view["motion_styles"]] == ["calm", "dynamic"]
    assert client.put(f"{base}/motion", json={"style": "dynamic"}).json()["motion_style"] == "dynamic"
    assert client.put(f"{base}/motion", json={"style": "taniec"}).status_code == 422
