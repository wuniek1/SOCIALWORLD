import io
import json
import zipfile

from PIL import Image

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 2000


def png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGBA", (300, 80), (10, 20, 30, 255)).save(buffer, "PNG")
    return buffer.getvalue()


def fill_brand(client, brand):
    base = f"/api/brands/{brand['id']}"
    client.patch(f"{base}/team/copywriter", json={"model": "gpt", "skills": []})
    client.post(f"{base}/memory", json={"kind": "rule", "text": "Nie pokazujemy twarzy dzieci"})
    client.post(f"{base}/channels", json={"address": "https://www.tiktok.com/@barista.ola", "role": "competitor"})
    client.put(f"{base}/topics/settings", json={"weekly": True, "weekday": 4, "time": "06:45", "focus": "parzenie w domu"})
    client.put(f"{base}/budget", json={"monthly_usd": 25})
    client.put(f"{base}/branding", json={"colors": {"primary": "#112233"}, "heading_font": "Fraunces", "body_font": ""})
    client.put(f"{base}/branding/logos/main", files={"file": ("logo.png", png(), "image/png")})
    client.put(f"{base}/branding/style-note", json={"note": "Ciepłe światło, ziarno filmu"})
    client.post(f"{base}/audience", json={"name": "Studenci", "interests": ["kawa"], "age_min": 19})
    client.post(f"{base}/branding/style-images", files={"file": ("wzor.png", png(), "image/png")})
    client.put(f"{base}/branding/fonts/body", files={"file": ("Moj_Font.ttf", b"\x00\x01\x00\x00" + b"\x00" * 40, "font/ttf")})
    asset = client.post(f"{base}/media", files={"file": ("rolka.mp4", MP4, "video/mp4")}).json()
    client.patch(f"{base}/media/{asset['id']}", json={"description": "Zaplecze", "tags": ["kawa"]})


def test_export_and_import_restore_the_brand(client, brand):
    fill_brand(client, brand)
    response = client.get(f"/api/brands/{brand['id']}/export?media=true")
    assert response.headers["content-type"] == "application/zip"
    assert "kawa-testowa-denega.zip" in response.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        names = set(archive.namelist())
        manifest = json.loads(archive.read("brand.json"))
    assert {"brand.json", "branding/logo-main.png", "branding/font-body.ttf"} <= names
    assert len([n for n in names if n.startswith("media/")]) == 1
    assert "secret" not in json.dumps(manifest).lower()
    assert not list(client.app.state.settings.data_dir.glob("*.zip"))

    created = client.post("/api/import", files={"file": ("marka.zip", response.content, "application/zip")}).json()
    assert created["name"] == "Kawa Testowa (import)"
    new = f"/api/brands/{created['brand_id']}"
    team = {m["agent_key"]: m for m in client.get(f"{new}/team").json()}
    assert team["copywriter"]["model"] == "gpt" and team["copywriter"]["skills"] == []
    assert "Nie pokazujemy twarzy dzieci" in [m["text"] for m in client.get(f"{new}/memory").json()]
    schedule = client.get(f"{new}/topics/settings").json()
    assert (schedule["weekly"], schedule["weekday"], schedule["time"]) == (True, 4, "06:45")
    view = client.get(f"{new}/branding").json()
    assert view["colors"]["primary"] == "#112233"
    assert [f["name"] for f in view["fonts"]] == ["Fraunces", "Moj Font"]
    assert view["logos"][0]["present"] is True
    assert view["style"]["note"] == "Ciepłe światło, ziarno filmu" and len(view["style"]["images"]) == 1
    assert [(s["name"], s["interests"]) for s in client.get(f"{new}/audience").json()] == [("Studenci", ["kawa"])]
    assets = client.get(f"{new}/media").json()["assets"]
    assert [(a["filename"], a["description"], a["tags"]) for a in assets] == [("rolka.mp4", "Zaplecze", ["kawa"])]
    costs = {b["name"]: b["budget"] for b in client.get("/api/costs").json()["brands"]}
    assert costs["Kawa Testowa (import)"] == 25


def test_own_agent_and_other_account_move_with_the_brand(client, brand):
    base = f"/api/brands/{brand['id']}"
    client.post(f"{base}/team", json={"name": "Radca", "duty": "Pilnuje prawa.", "task": "check",
                                      "instructions": "Sprawdź, czy materiał odsyła do prawnika."})
    client.post(f"{base}/channels", json={"address": "https://blog.example.pl/kawa", "role": "own", "platform": "other",
                                          "name": "Blog"})
    archive = client.get(f"{base}/export?media=false").content
    created = client.post("/api/import", files={"file": ("marka.zip", archive, "application/zip")}).json()
    new = f"/api/brands/{created['brand_id']}"
    agent = next(m for m in client.get(f"{new}/team").json() if m["agent_key"] == "wlasny-radca")
    assert (agent["name"], agent["task"], agent["duty"]) == ("Radca", "check", "Pilnuje prawa.")
    account = client.get(f"{new}/channels?role=own").json()[0]
    assert (account["platform"], account["title"], account["external_id"]) == (
        "other", "Blog", "https://blog.example.pl/kawa")


def test_export_without_media_is_small(client, brand):
    fill_brand(client, brand)
    content = client.get(f"/api/brands/{brand['id']}/export").content
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        assert not [n for n in archive.namelist() if n.startswith("media/")]
        assert json.loads(archive.read("brand.json"))["media"] == []


def _zip(manifest: dict, extra: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("brand.json", json.dumps(manifest))
        for name, data in extra.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def test_import_ignores_unsafe_and_fake_files(client):
    manifest = {"format": "ai-brand-studio/brand", "version": 1,
                "brand": {"name": "Zła", "niche": "Test bezpieczeństwa", "platforms": ["instagram"], "formats": ["graphics"]},
                "logos": ["../../evil.png", "branding/logo-main.png"],
                "media": [{"file": "media/../../x.mp4", "filename": "x.mp4"}, {"file": "media/a.mp4", "filename": "film.mp4"}]}
    content = _zip(manifest, {"../../evil.png": png(), "branding/logo-main.png": b"not an image", "media/a.mp4": b"MZ" * 20})
    created = client.post("/api/import", files={"file": ("x.zip", content, "application/zip")}).json()
    assert any("To nie jest obraz" in note for note in created["notes"])
    assert any("nie pasuje" in note for note in created["notes"])
    data_dir = client.app.state.settings.data_dir
    assert not (data_dir.parent / "evil.png").exists() and not (data_dir / "evil.png").exists()
    assert client.get(f"/api/brands/{created['brand_id']}/media").json()["assets"] == []

    assert client.post("/api/import", files={"file": ("x.zip", b"nie zip", "application/zip")}).status_code == 422
    other = _zip({"format": "inny/format", "brand": {}}, {})
    assert "nie jest plik" in client.post("/api/import", files={"file": ("x.zip", other, "application/zip")}).json()["detail"]


ANSWER = """Jasne! Oto dane projektu:
```json
{"format": "ai-brand-studio/brand", "version": 1,
 "brand": {"name": "Still Dad", "niche": "Wsparcie dla samotnych ojców", "tone": "Ciepły",
           "voice_do": ["Mówimy na Ty", "Konkret"], "platforms": ["Instagram", "MySpace"], "formats": [],
           "colors": {"primary": "#1F3A2E", "accent": "żółty"}},
 "fonts": {"heading": "Fraunces", "body": "Helvetica Neue"},
 "team": [{"key": "scriptwriter", "instructions": "Piszesz scenariusze rolek z hakiem w 2 sekundy.", "skills": ["hook", "magic"]},
          {"key": "virtual_hunter", "instructions": "x"}],
 "memory": [{"text": "Nie pokazujemy twarzy dzieci"}, {"text": "nie pokazujemy twarzy dzieci"}],
 "channels": [{"platform": "instagram", "role": "own", "address": "https://www.instagram.com/stilldad.pl/"}],
 "topics": {"focus": "codzienność taty"}}
```
Daj znać, jeśli coś poprawić."""


def test_transfer_from_other_ai(client):
    prompt = client.get("/api/transfer/prompt").json()["prompt"]
    assert "ai-brand-studio/brand" in prompt and "scriptwriter" in prompt

    preview = client.post("/api/transfer/preview", json={"text": ANSWER}).json()
    notes = " ".join(preview["notes"])
    assert "MySpace" in notes and "virtual_hunter" in notes and "Helvetica Neue" in notes and "grafiki" in notes
    assert preview["summary"]["brand"]["platforms"] == ["instagram"]
    assert preview["summary"]["brand"]["colors"] == {"primary": "#1F3A2E"}
    assert preview["summary"]["memory"] == ["Nie pokazujemy twarzy dzieci"]
    assert [a["key"] for a in preview["summary"]["team"]] == ["scriptwriter"]

    created = client.post("/api/transfer", json={"text": ANSWER}).json()
    base = f"/api/brands/{created['brand_id']}"
    brand = client.get(base).json()
    assert (brand["name"], brand["tone"], brand["voice_do"]) == ("Still Dad", "warm", "Mówimy na Ty\nKonkret")
    team = client.get(f"{base}/team").json()
    assert [m["agent_key"] for m in team] == ["scriptwriter"]
    channels = client.get(f"{base}/channels?role=own").json()
    assert channels and channels[0]["handle"] == "@stilldad.pl"


def test_transfer_explains_bad_answers(client):
    assert "nawiasami" in client.post("/api/transfer/preview", json={"text": "Nie mam danych."}).json()["detail"]
    broken = '{"format": "ai-brand-studio/brand", "brand": {"name": ""}}'
    assert "Poproś swoje AI" in client.post("/api/transfer/preview", json={"text": broken}).json()["detail"]
