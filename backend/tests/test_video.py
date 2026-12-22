import subprocess

import httpx
import pytest
from sqlmodel import Session, select

from studio.models import ProductionVideo
from studio.services import connections, montage
from studio.services.video import timeline
from tests import fake_claude, fake_media, fake_youtube


@pytest.fixture
def url(brand):
    return f"/api/brands/{brand['id']}/production"


@pytest.fixture
def studio(connect, monkeypatch):
    monkeypatch.setattr(fake_claude, "video_material", None)
    monkeypatch.setitem(fake_media.clip_state, "result", "completed")
    monkeypatch.setitem(fake_media.music_state, "paid_plan", True)
    monkeypatch.setattr(fake_media, "estimate_answer", {"usd": 0.36})
    fake_media.higgsfield_calls.clear()
    fake_media.elevenlabs_calls.clear()
    return connect("anthropic", "higgsfield", "elevenlabs")


def project(client, url):
    return client.post(url, json={"title": "Kwaśne espresso", "format": "short_video", "platform": "instagram"}).json()


def probe(path) -> str:
    return subprocess.run([montage.ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True).stderr


def test_integrations_check_keys(client):
    assert {p["key"] for p in client.get("/api/catalog").json()["providers"]} >= {"higgsfield", "elevenlabs"}
    def check(provider, secret):
        return connections.check(provider, secret, httpx.Client(transport=httpx.MockTransport(fake_youtube.route)))

    assert check("higgsfield", "hf-id:hf-secret").ok
    assert not check("higgsfield", "zly:klucz").ok
    assert check("elevenlabs", "el-good-key").ok
    assert check("recraft", "recraft-good").ok and not check("recraft", "rc-bad").ok
    assert check("elevenlabs", "el-zly-klucz").message.startswith("Klucz został odrzucony")
    assert "Voices (odczyt)" in check("elevenlabs", "el-no-voices").message


def test_needs_video_project_and_keys(connect, url):
    client = connect("anthropic")
    graphics = client.post(url, json={"title": "Grafika", "format": "graphics", "platform": "instagram"}).json()
    assert "krótkiego i długiego wideo" in client.post(f"{url}/{graphics['id']}/video").json()["detail"]
    item = project(client, url)
    assert "Podłącz ElevenLabs" in client.post(f"{url}/{item['id']}/video").json()["detail"]


def test_full_reel_is_planned_voiced_generated_and_assembled(studio, url):
    client = studio
    item = project(client, url)
    result = client.post(f"{url}/{item['id']}/video")
    assert result.status_code == 202, result.text
    reel = result.json()["video"]
    assert reel["status"] == "done" and reel["ready"] and reel["stage"] == ""
    assert [s["source"] for s in reel["scenes"]] == ["ai", "ai"]
    assert all(s["duration"] >= 1.5 for s in reel["scenes"])

    calls = fake_media.higgsfield_calls
    assert [c["model"] for c in calls] == ["kling-video/v3.0/std/text-to-video"] * 2
    assert calls[0]["body"]["aspect_ratio"] == "9:16" and calls[0]["body"]["sound"] == "off"
    assert 3 <= calls[0]["body"]["duration"] <= 15 and calls[0]["body"]["prompt"].startswith("Close-up")
    assert "Slow push-in" in calls[0]["body"]["prompt"] and "Style: 35mm" in calls[0]["body"]["prompt"]
    voice = next(c for c in fake_media.elevenlabs_calls if "with-timestamps" in c["path"])
    assert voice["path"] == "/v1/text-to-speech/v-ola/with-timestamps"  # pierwszy głos z konta
    assert voice["body"]["text"].startswith("Twoje espresso jest kwaśne?")
    music = next(c for c in fake_media.elevenlabs_calls if c["path"] == "/v1/music")
    assert music["body"]["force_instrumental"] is True and music["body"]["model_id"] == "music_v2_5"

    response = client.get(f"{url}/{item['id']}/video/file")
    assert response.headers["content-type"] == "video/mp4"
    path = client.app.state.settings.data_dir / "reel.mp4"
    path.write_bytes(response.content)
    info = probe(path)
    assert "1080x1920" in info and "h264" in info and "aac" in info

    costs = {p["key"]: p["spent"] for p in client.get("/api/costs").json()["purposes"]}
    assert costs["video_clip"] == pytest.approx(0.72)
    assert costs["video_voice"] > 0 and costs["video_music"] > 0 and costs["video_plan"] > 0
    note = client.get("/api/notifications").json()["items"][0]
    assert note["title"] == "Wideo gotowe: Kwaśne espresso"


def test_library_material_replaces_ai_clip(studio, url, brand, monkeypatch):
    client = studio
    asset = client.post(f"/api/brands/{brand['id']}/media",
                        files={"file": ("ekspres.mp4", fake_media.clip_bytes(), "video/mp4")}).json()
    monkeypatch.setattr(fake_claude, "video_material", asset["id"])
    item = project(client, url)
    reel = client.post(f"{url}/{item['id']}/video").json()["video"]
    assert [s["source"] for s in reel["scenes"]] == ["ai", "material"] and reel["ready"]
    assert len(fake_media.higgsfield_calls) == 1


def test_scene_again_and_montage_reuse_paid_work(studio, url):
    client = studio
    item = project(client, url)
    client.post(f"{url}/{item['id']}/video")
    fake_media.elevenlabs_calls.clear()
    fake_media.higgsfield_calls.clear()

    again = client.post(f"{url}/{item['id']}/video/scenes/1/again").json()["video"]
    assert again["ready"] and len(fake_media.higgsfield_calls) == 1 and fake_media.elevenlabs_calls == []
    client.post(f"{url}/{item['id']}/video/montage")
    assert len(fake_media.higgsfield_calls) == 1 and fake_media.elevenlabs_calls == []
    client.post(f"{url}/{item['id']}/video/voice/again")
    assert [c["path"] for c in fake_media.elevenlabs_calls] == ["/v1/text-to-speech/v-ola/with-timestamps"]
    assert len(fake_media.higgsfield_calls) == 1
    folder = client.app.state.settings.data_dir / "brands" / item["brand_id"] / "production" / str(item["id"]) / "wideo"
    assert len(list(folder.glob("rolka-*.mp4"))) == 1 and len(list(folder.glob("ujecie-*.mp4"))) == 2


def test_failed_clip_is_reported_and_resumed(studio, url, monkeypatch):
    client = studio
    item = project(client, url)
    monkeypatch.setitem(fake_media.clip_state, "result", "nsfw")
    reel = client.post(f"{url}/{item['id']}/video").json()["video"]
    assert reel["status"] == "failed" and "Nie powstało 2 z 2 ujęć" in reel["error"]
    assert all("filtr bezpieczeństwa" in s["error"] for s in reel["scenes"])
    assert client.get("/api/notifications").json()["items"][0]["tone"] == "error"

    monkeypatch.setitem(fake_media.clip_state, "result", "completed")
    fake_media.elevenlabs_calls.clear()
    resumed = client.post(f"{url}/{item['id']}/video").json()["video"]
    assert resumed["ready"] and [c["path"] for c in fake_media.elevenlabs_calls] == ["/v1/music"]


def test_no_balance_and_budget(studio, url, brand, monkeypatch):
    client = studio
    item = project(client, url)
    monkeypatch.setitem(fake_media.clip_state, "result", "broke")
    reel = client.post(f"{url}/{item['id']}/video").json()["video"]
    assert "Za mało środków na koncie API Higgsfield" in reel["scenes"][0]["error"]
    client.put(f"/api/brands/{brand['id']}/budget", json={"monthly_usd": 0})
    assert "budżet" in client.post(f"{url}/{item['id']}/video").json()["detail"]


def test_pro_quality_and_brand_voice(studio, url, brand):
    client = studio
    voices = client.get(f"/api/brands/{brand['id']}/branding/voices").json()
    assert [v["name"] for v in voices] == ["Ola", "Adam"]
    client.put(f"/api/brands/{brand['id']}/branding/voice", json={"voice_id": "v-adam", "voice_name": "Adam"})
    assert client.put(f"{url}/settings/video-quality", json={"video_quality": "pro"}).json()["video_quality"] == "pro"
    item = project(client, url)
    client.post(f"{url}/{item['id']}/video")
    assert fake_media.higgsfield_calls[0]["model"] == "kling-video/v3.0/pro/text-to-video"
    assert "/v-adam/" in fake_media.elevenlabs_calls[0]["path"]


def test_deleting_project_removes_video(studio, url):
    client = studio
    item = project(client, url)
    client.post(f"{url}/{item['id']}/video")
    assert client.delete(f"{url}/{item['id']}").status_code == 204
    with Session(client.app.state.engine) as session:
        assert session.exec(select(ProductionVideo)).all() == []


def test_timeline_gives_scene_lengths_and_word_times():
    scenes = [{"voice": "Twoje espresso jest kwaśne?"}, {"voice": "Zmień mielenie i temperaturę wody."}]
    text = " ".join(s["voice"] for s in scenes)
    times = [i * 0.1 for i in range(len(text))]
    durations, words = timeline(scenes, {"characters": list(text), "character_start_times_seconds": times,
                                         "character_end_times_seconds": [t + 0.1 for t in times]})
    assert durations[0] == pytest.approx(2.8) and durations[1] == pytest.approx(6.2 + 0.6 - 2.8)
    assert [w["text"] for w in words][:4] == ["Twoje", "espresso", "jest", "kwaśne?"]
    assert words[1]["start"] == pytest.approx(0.6)


def test_quote_before_ordering_lists_only_paid_steps_to_do(studio, url):
    client = studio
    item = project(client, url)
    quote = client.get(f"{url}/{item['id']}/video/quote").json()
    labels = [line["label"] for line in quote["lines"]]
    assert labels[0] == "Plan ujęć (Reżyser wideo)" and labels[1].startswith("Lektor ElevenLabs (")
    assert [label.split(" (")[0] for label in labels[2:]] == ["Klip AI, scena 1", "Klip AI, scena 2", "Muzyka ElevenLabs"]
    assert quote["all_ai"] and quote["quality"] == "std"
    assert quote["total"] == pytest.approx(sum(line["usd"] or 0 for line in quote["lines"]), abs=0.01)
    assert fake_media.higgsfield_calls == [] and fake_media.elevenlabs_calls == []  # wycena nic nie zleca

    client.post(f"{url}/{item['id']}/video")
    again = client.get(f"{url}/{item['id']}/video/quote", params={"reset": "clip", "scene": 1}).json()
    assert [line["label"] for line in again["lines"]] == ["Klip AI, scena 2 (3 s)"]
    assert again["total"] == pytest.approx(0.36)
    voice = client.get(f"{url}/{item['id']}/video/quote", params={"reset": "voice"}).json()
    assert [line["label"].split(" (")[0] for line in voice["lines"]] == ["Lektor ElevenLabs"]


def test_free_elevenlabs_plan_makes_reel_without_music_and_music_can_be_added(studio, url, monkeypatch):
    client = studio
    item = project(client, url)
    monkeypatch.setitem(fake_media.music_state, "paid_plan", False)
    reel = client.post(f"{url}/{item['id']}/video").json()["video"]
    assert reel["status"] == "done" and reel["ready"] and "wymaga płatnego planu" in reel["music_note"]
    assert "video_music" not in {p["key"] for p in client.get("/api/costs").json()["purposes"] if p["spent"]}
    assert all("Muzyka" not in line["label"] for line in client.get(f"{url}/{item['id']}/video/quote").json()["lines"])

    monkeypatch.setitem(fake_media.music_state, "paid_plan", True)
    quote = client.get(f"{url}/{item['id']}/video/quote", params={"reset": "music"}).json()
    assert [line["label"].split(" (")[0] for line in quote["lines"]] == ["Muzyka ElevenLabs"]
    fake_media.elevenlabs_calls.clear()
    fake_media.higgsfield_calls.clear()
    reel = client.post(f"{url}/{item['id']}/video/music").json()["video"]
    assert reel["ready"] and reel["music_note"] == ""
    assert [c["path"] for c in fake_media.elevenlabs_calls] == ["/v1/music"] and fake_media.higgsfield_calls == []


def test_with_openai_each_scene_starts_from_a_brand_style_frame(studio, url, brand, monkeypatch):
    from tests import fake_openai

    client = studio
    client.put("/api/integrations/openai", json={"secret": "sk-openai-good"})
    monkeypatch.setattr(fake_openai, "needs_verification", False)
    fake_openai.image_calls.clear()
    fake_media.uploads.clear()
    client.post(f"/api/brands/{brand['id']}/branding/style-images",
                files={"file": ("wzor.png", fake_media.photo(), "image/png")})
    item = project(client, url)

    quote = client.get(f"{url}/{item['id']}/video/quote").json()
    frames = [line for line in quote["lines"] if line["label"].startswith("Kadr w stylu marki")]
    assert len(frames) == 2 and frames[0]["usd"] > 0

    reel = client.post(f"{url}/{item['id']}/video").json()["video"]
    assert reel["ready"]
    assert [c["model"] for c in fake_media.higgsfield_calls] == ["kling-video/v3.0/std/image-to-video"] * 2
    body = fake_media.higgsfield_calls[0]["body"]
    assert body["image_url"].startswith("https://storage.higgsfield.test/") and "aspect_ratio" not in body
    assert [(u["type"]) for u in fake_media.uploads] == ["image/png", "image/png"]
    assert [(c["size"], c["references"]) for c in fake_openai.image_calls] == [("1024x1536", 1)] * 2
    frame, moved = fake_openai.image_calls[0]["prompt"], body["prompt"]
    assert "Close-up of sour espresso face, warm light\nStyle: 35mm" in frame and "push-in" not in frame
    assert moved.startswith("He winces. Slow push-in. Keep the subject") and "Close-up" not in moved
    costs = {p["key"]: p["spent"] for p in client.get("/api/costs").json()["purposes"]}
    assert costs["video_frame"] > 0
    assert all(scene["frame"] for scene in reel["scenes"])
    assert client.get(f"{url}/{item['id']}/video/scenes/1/frame").headers["content-type"] == "image/png"
    assert client.get(f"{url}/{item['id']}/video/scenes/9/frame").status_code == 404



def test_visual_review_of_reel_and_one_click_scene_fix(studio, url, brand, monkeypatch):
    from tests import fake_openai

    client = studio
    item = project(client, url)
    assert "Podłącz OpenAI" in client.post(f"{url}/{item['id']}/review/video").json()["detail"]
    client.put("/api/integrations/openai", json={"secret": "sk-openai-good"})
    assert "Najpierw przygotuj wideo" in client.post(f"{url}/{item['id']}/review/video").json()["detail"]
    monkeypatch.setattr(fake_openai, "needs_verification", False)
    client.post(f"/api/brands/{brand['id']}/branding/style-images",
                files={"file": ("wzor.png", fake_media.photo(), "image/png")})
    client.post(f"{url}/{item['id']}/video")
    fake_openai.vision.clear()

    done = client.post(f"{url}/{item['id']}/review/video").json()["reviews"]["video"]
    assert done["status"] == "done" and done["score"] == 72 and not done["outdated"]
    assert [issue["target"] for issue in done["issues"]] == [2, None, None]  # numer spoza rolki: uwaga ogólna
    assert fake_openai.vision[0]["images"] == 1 + 2  # wzorzec stylu i klatka z każdej sceny
    assert "Scena 2 (" in fake_openai.vision[0]["prompt"] and "Pierwsze 1 obrazy to wzorce" in fake_openai.vision[0]["prompt"]
    costs = {p["key"]: p["spent"] for p in client.get("/api/costs").json()["purposes"]}
    assert costs["visual_review"] > 0
    assert client.get("/api/notifications").json()["items"][0]["title"].endswith("– 72/100")

    fake_media.higgsfield_calls.clear()
    fixed = client.post(f"{url}/{item['id']}/video/scenes/1/again", json={"prompt": done["issues"][0]["prompt"]}).json()
    assert fixed["video"]["scenes"][1]["visual"] == "Dark moody espresso bar, low key light, empty lower third"
    assert len(fake_media.higgsfield_calls) == 1  # nowy klip tylko dla poprawianej sceny
    assert fixed["reviews"]["video"]["outdated"] is True


def test_unknown_clip_price_is_shown_and_logged(studio, url, monkeypatch):
    client = studio
    monkeypatch.setattr(fake_media, "estimate_answer", {"credits": 12})
    item = project(client, url)
    lines = client.get(f"{url}/{item['id']}/video/quote").json()["lines"]
    clips = [line for line in lines if line["label"].startswith("Klip AI")]
    assert all(line["usd"] is None and line["note"] == "Higgsfield nie podał ceny" for line in clips)

    client.post(f"{url}/{item['id']}/video")
    logs = list((client.app.state.settings.data_dir / "logs").glob("wycena-higgsfield-*.txt"))
    assert logs and '"credits": 12' in logs[0].read_text()


def test_caption_styles_chunk_words_and_highlight_each_spoken_word(tmp_path):
    scenes = [{"voice": "Twoje espresso jest kwaśne?"}, {"voice": "Zmień mielenie."}]
    text = " ".join(s["voice"] for s in scenes)
    times = [i * 0.1 for i in range(len(text))]
    _, words = timeline(scenes, {"characters": list(text), "character_start_times_seconds": times,
                                 "character_end_times_seconds": [t + 0.1 for t in times]})
    styles = montage.CAPTION_STYLES
    assert [c.text for c in montage.chunk_words(words, styles["highlight"])] == \
        ["Twoje espresso jest", "kwaśne?", "Zmień mielenie."]
    assert [c.text for c in montage.chunk_words(words, styles["dynamic"])] == \
        ["Twoje espresso", "jest kwaśne?", "Zmień mielenie."]
    captions = montage.chunk_words(words, styles["calm"])
    assert [c.text for c in captions] == ["Twoje espresso jest kwaśne?", "Zmień mielenie."]
    assert captions[0].end == captions[1].start and captions[0].word_starts[1] == pytest.approx(0.6)

    track = montage._caption_track(captions, 1080, None, styles["panel"], "#E0A84B", "#1F3A2E", 5.0,
                                   tmp_path).read_text()
    durations = [float(line.split()[1]) for line in track.splitlines() if line.startswith("duration")]
    assert sum(durations) == pytest.approx(5.0) and track.count("napis-0-") == 4


def test_old_plans_keep_their_captions():
    from studio.services.video import words_of

    old = {"captions": [{"text": "Twoje espresso", "start": 0.0, "end": 1.0},
                        {"text": "jest kwaśne?", "start": 1.0, "end": 2.0, "words": [[1.0, 1.3], [1.4, 2.0]]}]}
    assert [(w["text"], w["start"]) for w in words_of(old)] == [("Twoje", 0.0), ("espresso", 0.5), ("jest", 1.0),
                                                                ("kwaśne?", 1.4)]


def test_brand_caption_style_and_preview(client, brand):
    url = f"/api/brands/{brand['id']}/branding"
    view = client.get(url).json()
    assert view["caption_style"] == "highlight" and [s["key"] for s in view["caption_styles"]] == \
        ["highlight", "dynamic", "calm", "panel"]
    assert client.put(f"{url}/caption-style", json={"style": "neon"}).status_code == 422
    assert client.put(f"{url}/caption-style", json={"style": "panel"}).json()["caption_style"] == "panel"
    preview = client.get(f"{url}/caption-preview/dynamic")
    assert preview.headers["content-type"] == "image/png" and preview.content.startswith(b"\x89PNG")
    assert client.get(f"{url}/caption-preview/neon").status_code == 404


def test_brand_voice_settings_reach_the_narrator_and_preview(studio, url, brand):
    client = studio
    base = f"/api/brands/{brand['id']}/branding"
    voice = client.get(base).json()["voice"]
    assert voice["settings"]["stability"] == 0.5 and [p["key"] for p in voice["presets"]] == \
        ["natural", "expressive", "energetic", "calm"]
    energetic = next(p for p in voice["presets"] if p["key"] == "energetic")["settings"]
    assert client.put(f"{base}/voice-settings", json={**energetic, "speed": 1.5}).status_code == 422
    assert client.put(f"{base}/voice-settings", json=energetic).json()["voice"]["settings"]["speed"] == 1.12

    fake_media.elevenlabs_calls.clear()
    sample = client.post(f"{base}/voice-preview", json={**energetic, "stability": 0.2})
    assert sample.headers["content-type"] == "audio/mpeg" and len(sample.content) > 100
    call = fake_media.elevenlabs_calls[0]
    assert call["body"]["voice_settings"]["stability"] == 0.2 and "Kawa Testowa" in call["body"]["text"]
    costs = {p["key"]: p["spent"] for p in client.get("/api/costs").json()["purposes"]}
    assert costs["voice_preview"] > 0

    item = project(client, url)
    fake_media.elevenlabs_calls.clear()
    client.post(f"{url}/{item['id']}/video")
    narrator = next(c for c in fake_media.elevenlabs_calls if "with-timestamps" in c["path"])
    assert narrator["body"]["voice_settings"] == energetic


def test_voice_preview_needs_elevenlabs(client, brand):
    assert client.post(f"/api/brands/{brand['id']}/branding/voice-preview", json={}).status_code == 409


def test_reel_pacing_cuts_and_screen_text(studio, url, brand, tmp_path):
    from studio.services.production import draft_prompt
    from studio.services.video import _titles

    assert montage.cut_points(1.5) == [(0.0, 1.5, 1.0)]
    assert [zoom for _, _, zoom in montage.cut_points(4.0)] == [1.0, montage.PUNCH_IN]
    assert montage.cut_points(5.4)[-1][1] == 5.4

    item_class = type("Item", (), {"content": {"script": [{"on_screen": "Kwaśne espresso?"}, {"on_screen": ""}]}})
    titles = _titles(item_class(), [{"index": 0, "duration": 1.5}, {"index": 1, "duration": 3.0, "on_screen": "Mielenie"}])
    assert [(t.text, t.start, t.end, t.hook) for t in titles] == [("Kwaśne espresso?", 0.0, 1.5, True),
                                                                  ("Mielenie", 1.5, 4.5, False)]
    track = montage._title_track(titles, 1080, None, False, "#E0A84B", 6.0, tmp_path).read_text()
    durations = [float(line.split()[1]) for line in track.splitlines() if line.startswith("duration")]
    assert sum(durations) == pytest.approx(6.0)
    sizes = {montage.title_image(text, 1080, None, hook, False, "").size for text, hook in [("A", True), ("B", False)]}
    assert len(sizes) == 1  # jeden rozmiar klatek: wymóg ścieżki concat

    client = studio
    item = project(client, url)
    from sqlmodel import Session as DbSession

    from studio.models import ProductionItem
    with DbSession(client.app.state.engine) as session:
        prompt = draft_prompt(session, session.get(ProductionItem, item["id"]))
    assert "scena 1 to hak – najwyżej 1,5 s" in prompt
    tuning = client.get(f"/api/brands/{brand['id']}/branding").json()["tuning"]
    assert tuning["screen_text"] is True and tuning["punch_cuts"] is True
    client.put(f"/api/brands/{brand['id']}/branding/tuning", json={**tuning, "screen_text": False, "punch_cuts": False})
    assert client.post(f"{url}/{item['id']}/video").json()["video"]["ready"]


def test_reel_without_words_needs_no_narrator(studio, url, monkeypatch):
    script = [{"time": "", "visual": f"Odbicie lampy {number}", "voice": "", "on_screen": ""} for number in range(2)]
    monkeypatch.setitem(fake_claude.DRAFT, "script", script)
    item = project(studio, url)
    assert "Lektor" not in str(studio.get(f"{url}/{item['id']}/video/quote").json())
    video = studio.post(f"{url}/{item['id']}/video").json()["video"]
    assert video["ready"], video
    assert video["duration"] == pytest.approx(8.0)
    assert not [cost for cost in studio.get("/api/costs").json()["purposes"] if cost["key"] == "video_voice" and cost["spent"]]
