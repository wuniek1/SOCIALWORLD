import io

import httpx
import pytest
from PIL import Image

from studio.services import avatars
from tests.test_apify import add, apify  # noqa: F401


def folder(client, brand):
    return client.app.state.settings.data_dir / "brands" / brand["id"] / "avatars"


def test_refresh_keeps_pictures_after_the_address_expires(apify, brand):  # noqa: F811
    accounts = [add(apify, brand, address) for address in (
        "https://www.instagram.com/kawa.mistrz/", "https://www.facebook.com/KawiarniaPolska")]
    apify.post(f"/api/brands/{brand['id']}/channels/sync")
    assert len(list(folder(apify, brand).iterdir())) == 2

    apify.app.state.http = lambda: httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(403)))
    for account in accounts:
        response = apify.get(f"/api/brands/{brand['id']}/avatars/channel/{account['id']}")
        assert response.status_code == 200 and "max-age" in response.headers["cache-control"]
        assert Image.open(io.BytesIO(response.content)).size == (avatars.SIDE, avatars.SIDE)


def test_known_address_is_fetched_once_on_first_view(connect, brand):
    client = connect("youtube")
    account = client.post(f"/api/brands/{brand['id']}/channels",
                          json={"address": "@kawatestowa", "role": "own", "platform": "youtube"}).json()
    url = f"/api/brands/{brand['id']}/avatars/channel/{account['id']}"
    assert not folder(client, brand).exists()
    assert client.get(url).status_code == 200
    client.app.state.http = lambda: httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(403)))
    assert client.get(url).status_code == 200


def test_pictures_of_removed_accounts_are_cleaned_up(apify, brand):  # noqa: F811
    account = add(apify, brand, "https://www.instagram.com/kawa.mistrz/")
    add(apify, brand, "https://www.facebook.com/KawiarniaPolska")
    apify.post(f"/api/brands/{brand['id']}/channels/sync")
    apify.delete(f"/api/brands/{brand['id']}/channels/{account['id']}")
    apify.post(f"/api/brands/{brand['id']}/channels/sync")
    assert len(list(folder(apify, brand).iterdir())) == 1


def test_account_without_picture_or_from_another_brand_gives_404(apify, brand, brand_payload):  # noqa: F811
    account = add(apify, brand, "https://www.instagram.com/kawa.mistrz/")
    path = f"avatars/channel/{account['id']}"
    assert apify.get(f"/api/brands/{brand['id']}/{path}").status_code == 404
    apify.post(f"/api/brands/{brand['id']}/channels/sync")
    other = apify.post("/api/brands", json={**brand_payload, "name": "Inna"}).json()
    assert apify.get(f"/api/brands/{other['id']}/{path}").status_code == 404
    assert apify.get(f"/api/brands/{brand['id']}/avatars/logo/1").status_code == 422


@pytest.mark.parametrize(("url", "response"), [
    ("https://127.0.0.1/a.jpg", httpx.Response(200, content=b"x")),
    ("http://cdn.test/a.jpg", httpx.Response(200, content=b"x")),
    ("https://cdn.test/a.jpg", httpx.Response(302, headers={"location": "http://127.0.0.1/"})),
    ("https://cdn.test/a.jpg", httpx.Response(200, content=b"<html>")),
    ("https://cdn.test/a.jpg", httpx.Response(200, content=b"x" * (avatars.MAX_BYTES + 1))),
])
def test_unsafe_or_broken_pictures_are_not_saved(tmp_path, url, response):
    with httpx.Client(transport=httpx.MockTransport(lambda _: response)) as http:
        assert avatars.picture(http, tmp_path, "m1", url) is None
    assert not (tmp_path / "brands").exists()


def test_partner_from_search_keeps_the_picture(connect, brand):
    client = connect("youtube")
    base = f"/api/brands/{brand['id']}"
    client.put(f"{base}/discovery", json={"phrases": ["espresso"]})
    found = client.post(f"{base}/discovery/run").json()["candidates"][0]
    assert client.get(f"{base}/avatars/candidate/{found['id']}").status_code == 200
    client.post(f"{base}/audience/partners/from-candidates", json={"candidate_ids": [found["id"]]})
    partner = client.get(f"{base}/audience/partners").json()["partners"][0]
    assert client.get(f"{base}/avatars/partner/{partner['id']}").status_code == 200
    assert len(list(folder(client, brand).iterdir())) == 1
