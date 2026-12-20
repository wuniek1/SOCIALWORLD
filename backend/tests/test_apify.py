import pytest

from studio.services import connections
from tests import fake_apify, fake_youtube


@pytest.fixture
def apify(client, monkeypatch):
    monkeypatch.setattr(connections, "check", lambda provider, secret: connections.CheckResult(True, "ok"))
    fake_youtube.install(client.app)
    fake_apify.calls.clear()
    client.put("/api/integrations/apify", json={"secret": "apify_api_good"})
    return client


def add(client, brand, address):
    return client.post(f"/api/brands/{brand['id']}/channels", json={"address": address, "role": "competitor"}).json()


def test_one_actor_run_per_platform_for_all_profiles(apify, brand):
    add(apify, brand, "https://www.instagram.com/kawa.mistrz/")
    add(apify, brand, "https://www.tiktok.com/@barista.ola")
    add(apify, brand, "https://www.tiktok.com/@prywatny.profil")
    add(apify, brand, "https://www.facebook.com/KawiarniaPolska")
    add(apify, brand, "https://www.linkedin.com/company/kawa/")
    body = apify.post(f"/api/brands/{brand['id']}/channels/sync?role=competitor").json()

    assert sorted(call["actor"] for call in fake_apify.calls) == [
        "apify~facebook-posts-scraper", "apify~instagram-profile-scraper", "clockworks~tiktok-profile-scraper"]
    tiktok_call = next(c for c in fake_apify.calls if c["actor"].startswith("clockworks"))
    assert tiktok_call["input"]["profiles"] == ["barista.ola", "prywatny.profil"]
    assert tiktok_call["input"]["shouldDownloadVideos"] is False

    channels = {c["handle"]: c for c in body["channels"]}
    assert channels["@kawa.mistrz"]["subscribers"] == 85000 and channels["@kawa.mistrz"]["title"] == "Kawa Mistrz"
    assert channels["@barista.ola"]["subscribers"] == 52000
    assert "prywatny" in channels["@prywatny.profil"]["error"]
    assert channels["@KawiarniaPolska"]["title"] == "Kawiarnia Polska"
    assert channels["kawa"]["synced_at"] is None
    assert body["notes"] == []


def test_instagram_score_uses_reactions_and_tiktok_uses_views(apify, brand):
    ig = add(apify, brand, "https://www.instagram.com/kawa.mistrz/")
    tt = add(apify, brand, "https://www.tiktok.com/@barista.ola")
    apify.post(f"/api/brands/{brand['id']}/channels/sync")
    url = f"/api/brands/{brand['id']}/channels"

    ig_rows = {row["id"]: row for row in apify.get(f"{url}/{ig['id']}/videos").json()}
    assert ig_rows["A1"]["views"] is None and ig_rows["A1"]["kind"] == "reel"
    assert ig_rows["A1"]["url"] == "https://www.instagram.com/p/A1/"
    assert ig_rows["A2"]["vs_median"] == round(1280 / 1050, 2)
    tt_rows = {row["id"]: row for row in apify.get(f"{url}/{tt['id']}/videos").json()}
    assert tt_rows["t1"]["views"] == 400000 and tt_rows["t1"]["shares"] == 900


def test_missing_apify_token_and_rejected_runs(client, brand, monkeypatch):
    fake_youtube.install(client.app)
    profile = add(client, brand, "https://www.instagram.com/kawa.mistrz/")
    body = client.post(f"/api/brands/{brand['id']}/channels/sync").json()
    assert any("Apify" in note for note in body["notes"])
    assert client.post(f"/api/brands/{brand['id']}/channels/{profile['id']}/sync").status_code == 409

    monkeypatch.setattr(connections, "check", lambda provider, secret: connections.CheckResult(True, "ok"))
    client.put("/api/integrations/apify", json={"secret": "apify_api_good"})
    monkeypatch.setattr(fake_apify, "status", 402)
    synced = client.post(f"/api/brands/{brand['id']}/channels/{profile['id']}/sync").json()
    assert "limit planu" in synced["error"]
