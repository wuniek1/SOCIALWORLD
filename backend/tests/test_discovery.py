import pytest

from tests.test_channels import youtube  # noqa: F401  ta sama atrapa YouTube


@pytest.fixture
def url(brand):
    return f"/api/brands/{brand['id']}/discovery"


def test_default_profile_comes_from_brand(client, url):
    profile = client.get(url).json()
    assert profile["region"] == "PL"
    assert profile["language"] == "pl"
    assert profile["phrases"] == []


def test_profile_validation(client, url):
    assert client.put(url, json={"phrases": ["  "]}).status_code == 422
    assert client.put(url, json={"phrases": ["a", "b", "c", "d", "e", "f"]}).status_code == 422
    assert client.put(url, json={"phrases": ["kawa"], "period_days": 14}).status_code == 422
    assert client.put(url, json={"phrases": ["kawa"], "min_subscribers": 1000, "max_subscribers": 10}).status_code == 422
    saved = client.put(url, json={"phrases": ["kawa", "kawa", "espresso"]}).json()
    assert saved["phrases"] == ["kawa", "espresso"]
    assert saved["estimated_cost"] == 204


def test_run_ranks_small_viral_channel_first_and_skips_known(youtube, url, brand):
    youtube.post(f"/api/brands/{brand['id']}/channels", json={"address": "@kawatestowa", "role": "own"})
    youtube.put(url, json={"phrases": ["espresso", "mleko"]})
    found = youtube.post(f"{url}/run").json()
    assert [c["title"] for c in found] == ["Mały Kanał", "Gigant"]
    small = found[0]
    assert small["reach_ratio"] == 40.0
    assert small["phrases"] == ["espresso", "mleko"]
    assert small["best_video_title"] == "Viral espresso"


def test_size_and_format_filters(youtube, url):
    youtube.put(url, json={"phrases": ["espresso"], "max_subscribers": 100000})
    assert [c["title"] for c in youtube.post(f"{url}/run").json()] == ["Mały Kanał", "Kawa Testowa"]
    youtube.put(url, json={"phrases": ["espresso"], "video_format": "long"})
    found = youtube.post(f"{url}/run").json()
    assert [c["title"] for c in found] == ["Gigant"]
    assert found[0]["best_video_title"] == "Duży film"


def test_dismiss_and_add_remove_from_results(youtube, url, brand):
    youtube.put(url, json={"phrases": ["espresso"]})
    youtube.post(f"{url}/run")
    assert youtube.post(f"{url}/dismiss/UCdddddddddddddddddddddd").status_code == 204
    youtube.post(f"/api/brands/{brand['id']}/channels", json={"address": "UCcccccccccccccccccccccc", "role": "competitor"})
    titles = [c["title"] for c in youtube.get(f"{url}/results").json()]
    assert titles == ["Kawa Testowa"]
    again = [c["title"] for c in youtube.post(f"{url}/run").json()]
    assert "Gigant" not in again


def test_run_needs_phrases(youtube, url):
    assert youtube.post(f"{url}/run").status_code == 422
