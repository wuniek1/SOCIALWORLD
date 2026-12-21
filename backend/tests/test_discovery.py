import pytest

from studio.services import connections
from studio.services.web_discovery import parse_accounts
from tests import fake_claude, fake_youtube


@pytest.fixture
def url(brand):
    return f"/api/brands/{brand['id']}/discovery"


@pytest.fixture
def connect(client, monkeypatch):
    monkeypatch.setattr(connections, "check", lambda provider, secret: connections.CheckResult(True, "Połączono."))
    fake_youtube.install(client.app)

    def _connect(*providers):
        keys = {"youtube": "AIza-good", "anthropic": "sk-ant-good", "openai": "sk-openai-good"}
        for provider in providers:
            client.put(f"/api/integrations/{provider}", json={"secret": keys[provider]})
        return client

    return _connect


def test_default_profile_comes_from_brand(client, url, brand):
    profile = client.get(url).json()
    assert (profile["region"], profile["language"]) == ("PL", "pl")
    assert profile["phrases"] == [brand["niche"]]


def test_profile_validation(client, url):
    assert client.put(url, json={"phrases": ["  "]}).status_code == 422
    assert client.put(url, json={"phrases": list("abcdef")}).status_code == 422
    assert client.put(url, json={"phrases": ["kawa"], "period_days": 14}).status_code == 422
    assert client.put(url, json={"phrases": ["kawa"], "min_subscribers": 1000, "max_subscribers": 10}).status_code == 422
    saved = client.put(url, json={"phrases": ["kawa", "kawa", "espresso"]}).json()
    assert saved["phrases"] == ["kawa", "espresso"]
    assert saved["youtube_cost"] == 204


def test_parse_accounts_keeps_only_real_profile_links():
    accounts = parse_accounts(fake_claude.REPLY)
    assert [(a.platform, a.external_id) for a in accounts] == [
        ("instagram", "kawa.mistrz"), ("tiktok", "barista.ola"), ("youtube", "gigant")]
    assert accounts[1].content_types == ["shorts"]
    assert parse_accounts("brak listy") == []


def test_search_needs_a_connected_source(client, url):
    assert client.post(f"{url}/run").status_code == 409


def test_web_only_search_covers_all_platforms(connect, url):
    client = connect("anthropic")
    body = client.post(f"{url}/run").json()
    assert [c["platform"] for c in body["candidates"]] == ["instagram", "tiktok", "youtube"]
    assert any("YouTube" in note for note in body["notes"])


def test_both_sources_merge_same_youtube_channel(connect, url):
    client = connect("anthropic", "youtube")
    client.put(url, json={"phrases": ["espresso"]})
    body = client.post(f"{url}/run").json()
    candidates = body["candidates"]
    gigant = [c for c in candidates if c["title"] == "Gigant"]
    assert len(gigant) == 1
    assert gigant[0]["source"] == "web+youtube"
    assert gigant[0]["best_content_views"] == 300000
    assert gigant[0]["reason"].startswith("Największy kanał")
    youtube_only = [c["title"] for c in candidates if c["source"] == "youtube"]
    assert youtube_only == ["Mały Kanał", "Kawa Testowa"]
    assert body["notes"] == []


def test_rejected_claude_key_does_not_stop_youtube(connect, url, monkeypatch):
    client = connect("youtube")
    monkeypatch.setattr(connections, "check", lambda provider, secret: connections.CheckResult(True, "ok"))
    client.put("/api/integrations/anthropic", json={"secret": "sk-ant-bad-key"})
    client.put(url, json={"phrases": ["espresso"]})
    body = client.post(f"{url}/run").json()
    assert any("odrzucił klucz" in note for note in body["notes"])
    assert {c["source"] for c in body["candidates"]} == {"youtube"}


def test_dismiss_and_observe_hide_accounts(connect, url, brand):
    client = connect("anthropic")
    client.post(f"{url}/run")
    assert client.post(f"{url}/dismiss/tiktok/barista.ola").status_code == 204
    client.post(f"/api/brands/{brand['id']}/channels",
                json={"address": "https://www.instagram.com/kawa.mistrz/", "role": "competitor"})
    assert [c["title"] for c in client.get(f"{url}/results").json()] == ["Gigant"]
    again = [c["title"] for c in client.post(f"{url}/run").json()["candidates"]]
    assert again == ["Gigant"]


def test_clear_results_keeps_dismissed(connect, url):
    client = connect("anthropic")
    client.post(f"{url}/run")
    client.post(f"{url}/dismiss/tiktok/barista.ola")
    assert client.delete(f"{url}/results").status_code == 204
    assert client.get(f"{url}/results").json() == []
    again = [c["title"] for c in client.post(f"{url}/run").json()["candidates"]]
    assert "Barista Ola" not in again
