from datetime import timedelta

import pytest
from sqlmodel import Session

from studio.models import ChannelSnapshot, Video, now
from studio.services import connections
from studio.services.youtube import YouTubeError, parse_channel, parse_duration
from tests import fake_youtube


@pytest.fixture
def youtube(client, monkeypatch):
    monkeypatch.setattr(connections, "check", lambda provider, secret: connections.CheckResult(True, "Połączono."))
    client.put("/api/integrations/youtube", json={"secret": "AIza-good"})
    fake_youtube.install(client.app)
    return client


@pytest.mark.parametrize("text, kind, value", [
    ("https://www.youtube.com/@kawatestowa", "handle", "kawatestowa"),
    ("@kawatestowa", "handle", "kawatestowa"),
    ("https://youtube.com/channel/UCaaaaaaaaaaaaaaaaaaaaaa", "id", "UCaaaaaaaaaaaaaaaaaaaaaa"),
    ("youtube.com/user/stary", "username", "stary"),
])
def test_parse_channel(text, kind, value):
    ref = parse_channel(text)
    assert (ref.kind, ref.value) == (kind, value)


def test_parse_channel_rejects_legacy_and_garbage():
    for text in ("https://youtube.com/c/cokolwiek", "to nie jest kanał"):
        with pytest.raises(YouTubeError):
            parse_channel(text)


def test_parse_duration():
    assert parse_duration("PT12M3S") == 723
    assert parse_duration("PT1H") == 3600
    assert parse_duration("") == 0


def test_youtube_without_key_is_saved_and_synced_later(client, brand, monkeypatch):
    url = f"/api/brands/{brand['id']}/channels"
    saved = client.post(url, json={"address": "https://www.youtube.com/@kawatestowa", "role": "own"}).json()
    assert (saved["platform"], saved["external_id"], saved["synced_at"]) == ("youtube", "kawatestowa", None)
    assert client.post(f"{url}/{saved['id']}/sync").status_code == 409

    monkeypatch.setattr(connections, "check", lambda provider, secret: connections.CheckResult(True, "ok"))
    client.put("/api/integrations/youtube", json={"secret": "AIza-good"})
    fake_youtube.install(client.app)
    synced = client.post(f"{url}/{saved['id']}/sync").json()
    assert synced["external_id"] == "UCaaaaaaaaaaaaaaaaaaaaaa"
    assert synced["title"] == "Kawa Testowa"


def test_add_channel_syncs_and_competitor_completes_analysis_step(youtube, brand):
    url = f"/api/brands/{brand['id']}/channels"
    channel = youtube.post(url, json={"address": "https://www.youtube.com/@kawatestowa", "role": "own"}).json()
    assert channel["title"] == "Kawa Testowa"
    assert channel["subscribers"] == 1200
    assert channel["synced_at"]

    progress = lambda: {s["key"]: s["state"] for s in youtube.get(f"/api/brands/{brand['id']}").json()["progress"]}
    assert progress()["analysis"] == "todo"
    youtube.post(url, json={"address": "@konkurencja", "role": "competitor", "platform": "youtube"})
    assert progress()["analysis"] == "done"
    assert [c["title"] for c in youtube.get(f"{url}?role=own").json()] == ["Kawa Testowa"]

    assert youtube.post(url, json={"address": "@kawatestowa", "role": "competitor", "platform": "youtube"}).status_code == 422


def test_video_scores_compare_shorts_with_shorts(youtube, brand):
    url = f"/api/brands/{brand['id']}/channels"
    channel = youtube.post(url, json={"address": "@kawatestowa", "role": "own", "platform": "youtube"}).json()
    rows = {row["id"]: row for row in youtube.get(f"{url}/{channel['id']}/videos").json()}
    assert rows["v1"]["is_short"] and rows["v1"]["vs_median"] == 7.5
    assert not rows["v4"]["is_short"] and rows["v4"]["vs_median"] == 1.0
    assert rows["v1"]["engagement"] == round(12 / 9000 * 100, 2)


def test_hidden_subscribers_and_resync_keeps_history(youtube, brand):
    url = f"/api/brands/{brand['id']}/channels"
    channel = youtube.post(url, json={"address": "@konkurencja", "role": "competitor", "platform": "youtube"}).json()
    assert channel["subscribers"] is None
    synced = youtube.post(f"{url}/sync").json()
    assert len(synced["channels"]) == 1 and synced["channels"][0]["error"] == ""
    assert synced["notes"] == []


def test_rejected_key_is_stored_as_channel_error(youtube, brand, monkeypatch):
    url = f"/api/brands/{brand['id']}/channels"
    channel = youtube.post(url, json={"address": "@kawatestowa", "role": "own", "platform": "youtube"}).json()
    monkeypatch.setattr(fake_youtube, "handler", lambda request: fake_youtube.httpx.Response(403, json={}))
    fake_youtube.install(youtube.app)
    after = youtube.post(f"{url}/{channel['id']}/sync").json()
    assert "odrzucił klucz" in after["error"]
    assert after["title"] == "Kawa Testowa"


def test_delete_channel_removes_videos(youtube, brand):
    url = f"/api/brands/{brand['id']}/channels"
    channel = youtube.post(url, json={"address": "@kawatestowa", "role": "own", "platform": "youtube"}).json()
    assert youtube.delete(f"{url}/{channel['id']}").status_code == 204
    assert youtube.get(url).json() == []
    assert youtube.get(f"{url}/{channel['id']}/videos").status_code == 404


def test_unknown_host_is_rejected(client):
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400


@pytest.mark.parametrize("platform, text, handle", [
    ("instagram", "https://www.instagram.com/kawa.testowa/", "@kawa.testowa"),
    ("tiktok", "https://www.tiktok.com/@kawatestowa?lang=pl", "@kawatestowa"),
    ("tiktok", "@kawatestowa", "@kawatestowa"),
    ("facebook", "facebook.com/KawaTestowa", "@KawaTestowa"),
    ("linkedin", "https://www.linkedin.com/company/kawa-testowa/", "kawa-testowa"),
])
def test_add_profiles_from_other_platforms_without_youtube_key(client, brand, platform, text, handle):
    url = f"/api/brands/{brand['id']}/channels"
    profile = client.post(url, json={"address": text, "role": "competitor", "platform": platform}).json()
    assert (profile["platform"], profile["handle"]) == (platform, handle)
    assert client.post(url, json={"address": text, "role": "own", "platform": platform}).status_code == 422
    assert [c["platform"] for c in client.get(f"{url}?platform={platform}").json()] == [platform]
    assert client.post(f"{url}/{profile['id']}/sync").status_code == 409


def test_rejects_instagram_post_link(client, brand):
    url = f"/api/brands/{brand['id']}/channels"
    response = client.post(url, json={"address": "https://www.instagram.com/p/abc123/", "role": "competitor", "platform": "instagram"})
    assert response.status_code == 422


def test_platform_is_detected_from_link(client, brand):
    url = f"/api/brands/{brand['id']}/channels"
    profile = client.post(url, json={"address": "https://www.tiktok.com/@nowy.konkurent", "role": "competitor"}).json()
    assert profile["platform"] == "tiktok"
    assert client.post(url, json={"address": "@samanazwa", "role": "competitor"}).status_code == 422


def test_trends_show_history_growth_and_recent_materials(client, brand):
    url = f"/api/brands/{brand['id']}/channels"
    channel = client.post(url, json={"address": "https://www.instagram.com/kawa.mistrz/", "role": "competitor"}).json()
    fresh = client.post(url, json={"address": "https://www.instagram.com/nowa.kawa/", "role": "competitor"}).json()
    with Session(client.app.state.engine) as session:
        for days, subscribers in ((120, 10), (60, 800), (20, 1000), (1, 1100)):
            session.add(ChannelSnapshot(channel_id=channel["id"], taken_at=now() - timedelta(days=days), subscribers=subscribers))
        for days in (3, 10, 50):
            session.add(Video(channel_id=channel["id"], external_id=str(days), title="Kawa", published_at=now() - timedelta(days=days)))
        session.commit()
    trends = client.get(f"{url}/trends").json()
    assert trends[str(channel["id"])] == {"history": [800, 1000, 1100], "growth": 10.0, "recent": 2}
    assert trends[str(fresh["id"])] == {"history": [], "growth": None, "recent": 0}


def test_sync_and_remove_only_chosen_channels(youtube, brand):
    url = f"/api/brands/{brand['id']}/channels"
    first = youtube.post(url, json={"address": "@gigant", "role": "competitor", "platform": "youtube"}).json()
    second = youtube.post(url, json={"address": "https://www.instagram.com/kawa.mistrz/", "role": "competitor"}).json()
    # Tylko YouTube: bez uwagi o brakującym Apify, którą dałoby odświeżenie Instagrama.
    result = youtube.post(f"{url}/sync?role=competitor", json={"ids": [first["id"]]}).json()
    assert result["notes"] == [] and len(result["channels"]) == 2

    assert youtube.post(f"{url}/remove", json={"ids": [first["id"], 9999]}).status_code == 404
    assert len(youtube.get(url).json()) == 2
    assert youtube.post(f"{url}/remove", json={"ids": [first["id"]]}).status_code == 204
    assert [c["id"] for c in youtube.get(url).json()] == [second["id"]]


def test_several_own_accounts_in_one_platform(client, brand):
    url = f"/api/brands/{brand['id']}/channels"
    for address in ("https://www.instagram.com/kawa.pl", "https://www.instagram.com/kawa.sklep"):
        assert client.post(url, json={"address": address, "role": "own", "platform": "instagram"}).status_code == 201
    assert len(client.get(f"{url}?role=own&platform=instagram").json()) == 2


def test_other_account_needs_name_and_safe_link(client, brand):
    url = f"/api/brands/{brand['id']}/channels"

    def add(address, **extra):
        return client.post(url, json={"address": address, "role": "own", "platform": "other", "name": "Threads", **extra})

    saved = add("www.Threads.net/@Kawa.PL/").json()
    assert (saved["title"], saved["handle"], saved["external_id"]) == (
        "Threads", "threads.net/@Kawa.PL", "https://www.threads.net/@Kawa.PL")
    assert add("https://www.threads.net/@Kawa.PL").status_code == 422
    assert add("https://blog.pl", name=" ").status_code == 422
    assert add("https://blog.pl", role="competitor").status_code == 422
    for address in ("javascript:alert(1)", "ftp://blog.pl", "to nie link", "http://["):
        assert add(address).status_code == 422
    assert "Instagram" in add("https://www.instagram.com/kawa").json()["detail"]
    assert client.post(f"{url}/{saved['id']}/sync").status_code == 409
