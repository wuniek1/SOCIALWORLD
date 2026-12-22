"""Własne nagrania w rolce: fragment, oryginalny dźwięk i lektor, który w tej scenie milczy."""

import re
import subprocess

import pytest

from studio.services import montage, recordings, video
from tests import fake_media
from tests.test_video import project, studio, url  # noqa: F401


def film(seconds=6, sound=True) -> bytes:
    """Cisza przez 2 s, potem ton 1000 Hz: słychać, od którego miejsca gra nagranie."""
    tone = ["-f", "lavfi", "-i", f"sine=f=1000:duration={seconds}", "-af", "volume=0:enable='lt(t,2)'", "-c:a", "aac"] if sound else []
    return subprocess.run([montage.ffmpeg(), "-loglevel", "error", "-f", "lavfi", "-i",
                           f"testsrc=duration={seconds}:size=360x640:rate=24", *tone, "-pix_fmt", "yuv420p", "-f", "mp4",
                           "-movflags", "frag_keyframe+empty_moov", "pipe:1"], capture_output=True, check=True).stdout


def upload(client, brand, content=None):
    files = {"file": ("ekspert.mp4", content or film(), "video/mp4")}
    return client.post(f"/api/brands/{brand['id']}/media", files=files).json()["id"]


def loud(path, start, seconds, band="") -> float:
    """Średnia głośność fragmentu w dB; band: filtr, który zostawia tylko szukany dźwięk."""
    info = subprocess.run([montage.ffmpeg(), "-hide_banner", "-ss", str(start), "-t", str(seconds), "-i", str(path), "-af",
                           f"{band}volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.search(r"mean_volume: (-?[\d.]+|-inf) dB", info).group(1))


TONE = "bandpass=f=1000:width_type=h:w=50,"


def reel_file(client, brand, item):
    folder = client.app.state.settings.data_dir / "brands" / brand["id"] / "production" / str(item["id"]) / "wideo"
    return next(folder.glob("rolka-*.mp4"))


def test_chosen_before_ordering_saves_the_clip_and_keeps_original_sound(studio, url, brand):  # noqa: F811
    client = studio
    item = project(client, url)
    scene = f"{url}/{item['id']}/video/scenes/1/recording"
    result = client.put(scene, json={"asset_id": upload(client, brand), "start": 2, "end": 5, "sound": True})
    assert result.status_code == 200 and result.json()["recordings"]["1"]["end"] == 5, result.text
    labels = [line["label"] for line in client.get(f"{url}/{item['id']}/video/quote").json()["lines"]]
    assert any("scena 1" in label for label in labels) and not any("scena 2" in label for label in labels)

    reel = client.post(f"{url}/{item['id']}/video").json()["video"]
    assert reel["ready"] and [s["source"] for s in reel["scenes"]] == ["ai", "material"], reel
    assert reel["scenes"][1]["duration"] == 3 and len(fake_media.higgsfield_calls) == 1
    first = reel["scenes"][0]["duration"]
    assert reel["duration"] == pytest.approx(first + 3, abs=0.01)
    path = reel_file(client, brand, item)
    assert montage.probe(path)[0] == pytest.approx(first + 3, abs=0.15)
    assert loud(path, first + 0.3, 2.4, TONE) > loud(path, 0, first - 0.2, TONE) + 20  # ton tylko w scenie z nagraniem

    dropped = client.delete(scene).json()["video"]  # klipu AI jeszcze nie było, więc trzeba go zlecić
    assert not dropped["ready"] and (dropped["scenes"][1]["source"], dropped["scenes"][1]["status"]) == ("ai", "pending")
    finished = client.post(f"{url}/{item['id']}/video").json()["video"]
    assert finished["ready"] and len(fake_media.higgsfield_calls) == 2


def test_ready_reel_changes_for_free_and_paid_clip_comes_back(studio, url, brand):  # noqa: F811
    client = studio
    item = project(client, url)
    before = client.post(f"{url}/{item['id']}/video").json()["video"]
    fake_media.higgsfield_calls.clear()
    fake_media.elevenlabs_calls.clear()
    scene = f"{url}/{item['id']}/video/scenes/0/recording"
    asset = upload(client, brand)
    client.put(scene, json={"asset_id": asset, "start": 1, "end": 4, "sound": True})
    changed = client.put(scene, json={"asset_id": asset, "start": 2, "end": 4, "sound": True}).json()["video"]
    assert changed["ready"] and changed["scenes"][0]["duration"] == 2 and changed["scenes"][0]["recording"]["start"] == 2
    back = client.delete(scene).json()
    assert back["video"]["ready"] and back["video"]["duration"] == before["duration"] and back["recordings"] == {}
    assert [s["source"] for s in back["video"]["scenes"]] == ["ai", "ai"]
    assert fake_media.higgsfield_calls == [] and fake_media.elevenlabs_calls == []

    client.put(scene, json={"asset_id": asset, "start": 2, "end": 4, "sound": True})
    again = client.post(f"{url}/{item['id']}/video/scenes/0/again").json()  # „Zamień na klip AI”
    assert again["video"]["scenes"][0]["recording"] is None and again["recordings"] == {} and len(fake_media.higgsfield_calls) == 1


def test_without_original_sound_the_narrator_keeps_talking(studio, url, brand):  # noqa: F811
    client = studio
    item = project(client, url)
    before = client.post(f"{url}/{item['id']}/video").json()["video"]
    asset = upload(client, brand)
    after = client.put(f"{url}/{item['id']}/video/scenes/0/recording",
                       json={"asset_id": asset, "start": 2, "end": 4, "sound": False}).json()["video"]
    assert after["ready"] and after["duration"] == before["duration"]
    assert loud(reel_file(client, brand, item), 0, 1.5, TONE) < -40


def test_wrong_fragment_is_explained(studio, url, brand):  # noqa: F811
    client = studio
    item = project(client, url)
    asset, silent = upload(client, brand), upload(client, brand, film(sound=False))
    scene = f"{url}/{item['id']}/video/scenes"

    def problem(index=0, **changes):
        answer = client.put(f"{scene}/{index}/recording", json={"asset_id": asset, "start": 0, "end": 3, "sound": True, **changes})
        assert answer.status_code == 422, answer.text
        return answer.json()["detail"]

    assert "wcześniejszy początek" in problem(start=9, end=12)
    assert "fragment od" in problem(start=2, end=2.2)
    assert "nie ma dźwięku" in problem(asset_id=silent)
    assert "Materiałów" in problem(asset_id=9999)
    assert "Nie ma takiej sceny" in problem(index=7)


def test_narrator_is_cut_and_captions_move_with_the_recording(tmp_path):
    words = [{"text": word, "start": n * 0.5, "end": n * 0.5 + 0.4} for n, word in enumerate(["raz", "dwa", "trzy", "cztery", "pięć"])]
    scenes = [{"voice": "raz dwa", "duration": 1.5, "recording": None},
              {"voice": "trzy", "duration": 1.5, "recording": {"start": 4, "end": 9, "sound": True}},
              {"voice": "cztery pięć", "duration": 1.6}, {"voice": "", "duration": 1.5}]
    files = [tmp_path / f"{n}.mp4" for n in range(4)]
    parts, kept = video._speech(scenes, words, tmp_path / "lektor.mp3", files)
    assert [(p.path and p.path.name, p.start, p.length) for p in parts] == [
        ("lektor.mp3", 0.0, 1.5), ("1.mp4", 4, 5), ("lektor.mp3", 1.5, 1.6), (None, 0.0, 1.5)]
    assert parts[0].end == 1.0 and [(w["text"], w["start"]) for w in kept] == [
        ("raz", 0.0), ("dwa", 0.5), ("cztery", 6.5), ("pięć", 7.0)]
    assert recordings.length(scenes[1]) == 5


def test_new_script_from_agents_forgets_recordings(studio, url, brand):  # noqa: F811
    client = studio
    item = project(client, url)
    client.put(f"{url}/{item['id']}/video/scenes/0/recording",
               json={"asset_id": upload(client, brand), "start": 0, "end": 3, "sound": True})
    client.post(f"{url}/{item['id']}/revise", json={"feedback": "Krócej, proszę"})
    assert next(p for p in client.get(url).json()["items"] if p["id"] == item["id"])["recordings"] == {}
