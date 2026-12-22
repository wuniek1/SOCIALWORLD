"""Zdjęcia do zachowania: ten sam produkt albo osoba w grafikach, rolce i ocenie."""

import io

import pytest
from PIL import Image

from studio.models import MediaAsset
from studio.services import media, subjects
from tests import fake_claude, fake_media, fake_openai

SLIDES = [{"headline": "Felga", "body": ""}, {"headline": "Detal", "body": ""}]


@pytest.fixture
def url(brand):
    return f"/api/brands/{brand['id']}/production"


@pytest.fixture
def client(connect, monkeypatch):
    monkeypatch.setitem(fake_claude.DRAFT, "slides", SLIDES)
    monkeypatch.setattr(fake_openai, "needs_verification", False)
    for calls in (fake_openai.image_calls, fake_openai.vision, fake_claude.requests):
        calls.clear()
    return connect("anthropic", "openai")


def project(client, url, format_="graphics"):
    return client.post(url, json={"title": "Koło 560 SEC", "format": format_, "platform": "instagram"}).json()


def upload(client, brand, name="felga.png"):
    return client.post(f"/api/brands/{brand['id']}/media", files={"file": (name, fake_media.photo(), "image/png")}).json()["id"]


def asked(tool):
    return next(r for r in fake_claude.requests if r["tools"][0]["name"] == tool)["messages"][0]["content"]


def test_graphics_keep_the_subject_and_stay_in_one_place(client, brand, url):
    photo = upload(client, brand)
    client.patch(f"/api/brands/{brand['id']}/media/{photo}", json={"description": "Felga z 15 otworami", "tags": []})
    client.post(f"/api/brands/{brand['id']}/branding/style-images", files={"file": ("w.png", fake_media.photo(), "image/png")})
    item = project(client, url)
    assert client.put(f"{url}/{item['id']}/subjects", json={"asset_ids": [photo]}).json()["subjects"] == [photo]
    client.post(f"{url}/{item['id']}/images")

    first, second = fake_openai.image_calls
    assert (first["references"], second["references"]) == (2, 3)  # drugi obraz widzi też pierwszy
    assert first["prompt"].startswith("Image 1: photos of the real subject.") and "Image 2: brand style" in first["prompt"]
    assert "Image 2: another picture from the same shoot" in second["prompt"] and "Image 3: brand style" in second["prompt"]
    assert "Markings that belong to the referenced subject stay" in first["prompt"]
    picture, text = asked("zapisz_obrazy")
    assert picture["source"]["media_type"] == "image/jpeg" and "1. Felga z 15 otworami" in text["text"]
    assert "Felga z 15 otworami" in asked("zapisz_poprawki_promptow")

    client.post(f"{url}/{item['id']}/review/graphics")
    assert fake_openai.vision[0]["images"] == 1 + 1 + 2 and "- wierność:" in fake_openai.vision[0]["prompt"]


def test_without_photos_nothing_changes(client, url):
    item = project(client, url)
    client.post(f"{url}/{item['id']}/images")
    assert all("references" not in call and "No text, letters" in call["prompt"] for call in fake_openai.image_calls)
    assert isinstance(asked("zapisz_obrazy"), str) and "Zdjęcia do zachowania" not in asked("zapisz_obrazy")


def test_only_photos_of_this_brand_and_deleted_ones_disappear(client, brand, url):
    item, photo = project(client, url), upload(client, brand)
    address = f"{url}/{item['id']}/subjects"
    notes = client.post(f"/api/brands/{brand['id']}/media", files={"file": ("opis.txt", b"tekst", "text/plain")}).json()["id"]
    for wrong in ([999], [notes]):
        assert "z Materiałów tej marki" in client.put(address, json={"asset_ids": wrong}).json()["detail"]
    many = [upload(client, brand, f"{n}.png") for n in range(5)]
    assert "najwyżej 4" in client.put(address, json={"asset_ids": many}).json()["detail"]
    client.put(address, json={"asset_ids": [photo, photo]})
    client.delete(f"/api/brands/{brand['id']}/media/{photo}")
    assert client.get(url).json()["items"][0]["subjects"] == []


def test_reel_keeps_the_subject_in_every_frame(client, brand, url):
    item, photo = project(client, url, "short_video"), upload(client, brand)
    client.put(f"{url}/{item['id']}/subjects", json={"asset_ids": [photo]})
    client.put("/api/integrations/elevenlabs", json={"secret": "el-good-key"})
    client.put("/api/integrations/higgsfield", json={"secret": "hf-id:hf-secret"})
    client.delete("/api/integrations/openai")
    assert "nie zachowa produktu" in client.get(f"{url}/{item['id']}/video/quote").json()["detail"]
    client.put("/api/integrations/openai", json={"secret": "sk-openai-good"})
    fake_media.higgsfield_calls.clear()
    assert client.post(f"{url}/{item['id']}/video").json()["video"]["ready"]
    assert [call["references"] for call in fake_openai.image_calls] == [1, 2]
    assert "any face stay identical" in fake_media.higgsfield_calls[0]["body"]["prompt"]
    assert asked("zapisz_plan_wideo")[0]["type"] == "image"


def test_photo_is_upright_without_location_and_on_white(tmp_path):
    asset = MediaAsset(brand_id="m", kind="image", filename="a.png", stored="a.png", size=1)
    path = media.path_of(tmp_path, asset)
    path.parent.mkdir(parents=True)
    exif = Image.Exif()
    exif[0x0112] = 6  # telefon trzymany pionowo
    exif[0x010F] = "Aparat"
    Image.new("RGBA", (400, 200), (0, 0, 0, 0)).save(path, exif=exif)
    with Image.open(io.BytesIO(subjects.photos(tmp_path, [asset], 1024)[0])) as picture:
        assert picture.size == (200, 400) and picture.getpixel((5, 5)) == (255, 255, 255) and not picture.getexif()


def test_own_description_is_not_rewritten(client, url):
    item = project(client, url)
    image = client.post(f"{url}/{item['id']}/images").json()["images"][0]
    asked_before = len(fake_claude.requests)
    own = "Photorealistic automotive photo, " + "18-inch wheels with 15 slots, " * 50
    again = client.post(f"{url}/{item['id']}/images/{image['id']}/again", json={"prompt": own, "own": True, "quality": "high"}).json()
    call = fake_openai.image_calls[-1]
    assert again["images"][0]["prompt"] == own.strip() and call["quality"] == "high"
    assert call["prompt"].startswith(f"{own.strip()}\n\nFraming:") and "Style:" not in call["prompt"]
    assert len(fake_claude.requests) == asked_before
