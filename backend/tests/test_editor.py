"""Edytor wideo: zapis montażu, podgląd z tych samych obrazów i nowa wersja pliku bez kosztów."""

import io
import subprocess

import pytest
from PIL import Image

from studio.catalog.editing import EFFECTS
from studio.services import editing, montage
from tests import fake_media
from tests.test_recordings import film, loud, upload
from tests.test_video import project, studio, url  # noqa: F401


@pytest.fixture
def reel(studio, url):  # noqa: F811
    """Projekt z gotową rolką Załogi: adres edytora i projekt."""
    item = project(studio, url)
    item = studio.post(f"{url}/{item['id']}/video").json()
    fake_media.higgsfield_calls.clear()
    fake_media.elevenlabs_calls.clear()
    return f"{url}/{item['id']}/video", item


def files(client, item):
    folder = client.app.state.settings.data_dir / "brands" / item["brand_id"] / "production" / str(item["id"]) / "wideo"
    return folder, sorted(path.name for path in folder.glob("*.mp4") if path.name.startswith(("rolka", "edycja")))


def picture(client, brand, color=(255, 0, 0, 255), size=(200, 100)):
    buffer = io.BytesIO()
    Image.new("RGBA", size, color).save(buffer, "PNG")
    return client.post(f"/api/brands/{brand['id']}/media", files={"file": ("plama.png", buffer.getvalue(), "image/png")}).json()["id"]


def pixel(path, second, x, y):
    png = subprocess.run([montage.ffmpeg(), "-loglevel", "error", "-ss", str(second), "-i", str(path), "-frames:v", "1", "-f",
                          "image2pipe", "-vcodec", "png", "pipe:1"], capture_output=True, check=True).stdout
    frame = Image.open(io.BytesIO(png)).convert("RGB")
    return frame.getpixel((round(x * frame.width), round(y * frame.height)))


def current(client, url, item):  # noqa: F811
    return next(p for p in client.get(url).json()["items"] if p["id"] == item["id"])["video"]


def test_editor_opens_the_crew_reel_and_changes_nothing(studio, url, reel):  # noqa: F811
    base, item = reel
    opened = studio.get(f"{base}/edit").json()
    edit = opened["edit"]
    assert [clip["source"] for clip in edit["clips"]] == ["scene:0", "scene:1"] and not opened["edited"]
    assert sum(clip["length"] for clip in edit["clips"]) == pytest.approx(item["video"]["duration"], abs=0.01)
    assert [part["clip"] for part in edit["voice"]] == ["scena-1", "scena-2"] and edit["voice"][0]["at"] == 0
    assert opened["captions"][0]["active"] == 0 and edit["music"]["source"] == "music"
    assert current(studio, url, item)["edited"] is False


def test_new_version_is_free_and_crew_version_comes_back(studio, url, reel):  # noqa: F811
    base, item = reel
    folder, (crew_file,) = files(studio, item)
    edit = studio.get(f"{base}/edit").json()["edit"]
    second = edit["clips"][1]
    edit["clips"], edit["voice"] = [second], [{**edit["voice"][1], "at": 0}]
    edit["layers"] = []
    assert studio.put(f"{base}/edit", json=edit).status_code == 200
    assert files(studio, item)[1] == [crew_file]  # zapis roboczy nie zmienia pliku
    assert studio.post(f"{base}/edit/render").status_code == 202
    after = current(studio, url, item)
    assert after["status"] == "done" and after["edited"] and after["edit_ready"], after
    assert after["duration"] == pytest.approx(second["length"], abs=0.05)
    names = files(studio, item)[1]
    assert len(names) == 2 and crew_file in names
    assert montage.probe(folder / names[0])[0] == pytest.approx(second["length"], abs=0.1)
    assert fake_media.higgsfield_calls == [] and fake_media.elevenlabs_calls == []

    assert "Twój montaż" in studio.post(f"{base}/voice/again").json()["detail"]
    studio.put(f"/api/brands/{item['brand_id']}/budget", json={"monthly_usd": 0})  # powrót działa bez budżetu
    assert studio.delete(f"{base}/edit").status_code == 202
    back = current(studio, url, item)
    assert not back["edited"] and back["duration"] == pytest.approx(item["video"]["duration"], abs=0.1)
    assert files(studio, item)[1] == [crew_file]


def test_new_take_lands_in_the_edited_reel(studio, url, reel):  # noqa: F811
    base, item = reel
    edit = studio.get(f"{base}/edit").json()["edit"]
    edit["clips"][0]["length"] = 1.0
    studio.put(f"{base}/edit", json=edit)
    after = studio.post(f"{base}/scenes/1/again").json()["video"]
    assert after["edited"] and after["edit_ready"] and len(fake_media.higgsfield_calls) == 1
    studio.delete(f"{base}/edit")  # stara wersja Załogi miała poprzednie ujęcie, więc powstaje nowa
    assert [name[:5] for name in files(studio, item)[1]] == ["rolka"]


def test_layers_effects_transitions_and_sound_reach_the_file(studio, url, brand, reel):  # noqa: F811
    base, item = reel
    recording, red, clear = upload(studio, brand), picture(studio, brand), picture(studio, brand, (0, 0, 255, 0))
    edit = studio.get(f"{base}/edit").json()["edit"]
    edit |= {"voice": [], "captions": {"on": False, "style": "calm"}, "music": {"source": "", "volume": 0}, "clips": [
        {"id": "a", "source": f"material:{red}", "length": 2, "effect": "mono", "motion": "in"},
        {"id": "b", "source": f"material:{recording}", "start": 2, "length": 2, "transition": "fade", "volume": 1},
        {"id": "c", "source": "scene:0", "length": 1, "transition": "slideleft", "zoom": 1.5, "motion": "punch"}], "layers": [
        {"id": "w1", "kind": "image", "source": f"material:{red}", "at": 0.5, "length": 1, "x": 0.5, "y": 0.25, "width": 0.4,
         "opacity": 0.5},
        {"id": "w2", "kind": "image", "source": f"material:{clear}", "at": 0, "length": 1, "x": 0.5, "y": 0.75, "width": 0.4},
        {"id": "w3", "kind": "video", "source": f"material:{recording}", "at": 3, "length": 2, "x": 0.3, "y": 0.8, "width": 0.3,
         "frame": "circle", "enter": "up", "effect": "warm"},
        {"id": "w4", "kind": "text", "at": 1, "x": 0.5, "y": 0.5, "text": "Zażółć\ngęślą jaźń", "look": "panel", "enter": "side"}]}
    saved = studio.put(f"{base}/edit", json=edit)
    assert saved.status_code == 200 and saved.json()["captions"] == [], saved.text
    studio.post(f"{base}/edit/render")
    after = current(studio, url, item)
    assert after["status"] == "done", after["error"]
    folder, names = files(studio, item)
    path = folder / names[0]
    assert montage.probe(path)[0] == pytest.approx(5, abs=0.1)

    gray = pixel(path, 0.2, 0.5, 0.25)
    assert max(gray) - min(gray) < 8  # czarno-biały
    mixed = pixel(path, 1.0, 0.5, 0.25)
    assert mixed[0] == pytest.approx((gray[0] + 255) / 2, abs=10) and mixed[1] == pytest.approx(gray[1] / 2, abs=10)  # krycie 50%
    assert pixel(path, 0.5, 0.5, 0.75) == pytest.approx(gray, abs=6)  # przezroczysty PNG niczego nie zasłania
    assert loud(path, 2.3, 1.4) > loud(path, 0.2, 1.4) + 20  # dźwięk nagrania tylko w jego ujęciu


def test_preview_pictures_match_layers(studio, brand, reel):  # noqa: F811
    base, _ = reel
    asset = picture(studio, brand, size=(400, 200))
    layer = {"id": "x", "kind": "image", "source": f"material:{asset}", "width": 0.5, "frame": "circle"}
    answer = studio.post(f"{base}/edit/picture", json={"layer": layer})
    image = Image.open(io.BytesIO(answer.content))
    assert image.size == (540, 540) and image.getpixel((0, 0))[3] == 0 and image.getpixel((270, 270)) == (255, 0, 0, 255)
    assert image.getpixel((270, 4))[:3] == (224, 168, 75)  # ramka w akcencie marki
    ring = {"id": "x", "kind": "video", "source": "material:1", "width": 0.5}
    assert studio.post(f"{base}/edit/picture", json={"layer": {**ring, "source": "material:999"}}).status_code == 422
    caption = studio.post(f"{base}/edit/picture", json={"caption": "Zmień mielenie", "active": 1, "style": "panel"})
    assert Image.open(io.BytesIO(caption.content)).width == 1080


def test_sources_are_described_and_odd_films_get_a_copy(studio, brand, reel):  # noqa: F811
    base, _ = reel
    asset = upload(studio, brand)
    info = studio.get(f"{base}/edit/sources/material:{asset}").json()
    assert info["ready"] and info["sound"] and info["duration"] == pytest.approx(6, abs=0.1) and info["ratio"] == pytest.approx(0.5625, abs=0.01)
    assert info["gain"] != 1
    odd = subprocess.run([montage.ffmpeg(), "-loglevel", "error", "-i", "pipe:0", "-c:v", "mpeg4", "-f", "mp4", "-movflags",
                          "frag_keyframe+empty_moov", "pipe:1"], input=film(), capture_output=True, check=True).stdout
    phone = f"{base}/edit/sources/material:{upload(studio, brand, odd)}"
    assert studio.get(f"{phone}/file").status_code == 409
    assert studio.get(phone).json()["ready"] is False  # w testach kopia powstaje od razu po odpowiedzi
    assert studio.get(phone).json()["ready"] is True
    assert studio.get(f"{phone}/file").status_code == 200 and studio.get(f"{phone}/thumb").status_code == 200
    assert studio.get(f"{base}/edit/sources/..%2Fsecret/file").status_code in {404, 422}
    media_folder = studio.app.state.settings.data_dir / "brands" / brand["id"] / "media" / editing.PREVIEWS
    assert any(media_folder.iterdir())
    for one in studio.get(f"/api/brands/{brand['id']}/media").json()["assets"]:
        studio.delete(f"/api/brands/{brand['id']}/media/{one['id']}")
    assert not any(media_folder.iterdir())


def test_wrong_edits_are_refused(client, studio, brand, reel):  # noqa: F811
    base, item = reel
    edit = studio.get(f"{base}/edit").json()["edit"]
    clip = edit["clips"][0]
    for wrong in ({**edit, "clips": []}, {**edit, "clips": [{**clip, "source": "../plik"}]}, {**edit, "obcy": 1},
                  {**edit, "clips": [{**clip, "source": "material:999"}]}, {**edit, "clips": [{**clip, "effect": "neon"}]}):
        assert studio.put(f"{base}/edit", json=wrong).status_code == 422
    other = client.post("/api/brands", json={"name": "Inna", "niche": "Coś innego", "audience": "Każdy"})
    if other.status_code < 300:
        foreign = f"/api/brands/{other.json()['id']}/production/{item['id']}/video/edit"
        assert client.get(foreign).status_code == 404


def test_editor_needs_a_ready_reel(studio, url):  # noqa: F811
    item = project(studio, url)
    assert "Najpierw przygotuj wideo" in studio.get(f"{url}/{item['id']}/video/edit").json()["detail"]


def test_words_follow_cut_and_corrected_speech():
    words = [{"text": word, "start": n * 0.5, "end": n * 0.5 + 0.4} for n, word in enumerate(["raz", "dwa", "trzy", "cztery"])]
    clip = editing.Clip(id="a", source="scene:0", length=5)

    def spoken(**fields):
        part = editing.Speech(**{"id": "l", "clip": "a", "at": 2, "start": 0.5, "end": 1.5, **fields})
        return [(w["text"], w["start"]) for w in editing.spoken_words(editing.Edit(clips=[clip], voice=[part]), words)]

    assert spoken() == [("dwa", 2.0), ("trzy", 2.5)]
    assert spoken(text="DWA trzy!") == [("DWA", 2.0), ("trzy!", 2.5)]
    assert [text for text, _ in spoken(text="dwa i trzy")] == ["dwa", "i", "trzy"]
    assert editing.Edit(clips=[clip], voice=[editing.Speech(id="l", clip="a", at=4.5, start=0, end=2)]).total == 6.5


def test_effects_keep_gray_neutral_except_tints():
    for key in ("none", "contrast", "mono", "vivid", "soft"):
        matrix = EFFECTS[key].matrix
        if matrix:
            values = [round(sum(matrix[i:i + 3]) * 0.5 + matrix[i + 3], 3) for i in (0, 4, 8)]
            assert max(values) - min(values) < 0.005
