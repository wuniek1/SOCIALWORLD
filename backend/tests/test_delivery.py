from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlmodel import Session

from studio.models import ProductionImage, ProductionItem, ProductionVideo, Publication
from studio.services import connections, delivery, diagnostics, graphics, publishing, video
from tests import fake_youtube, fake_zernio

CONSENT = {"when": "now"}


@pytest.fixture
def studio(connect):
    fake_zernio.reset()
    return connect("anthropic", "zernio")


@pytest.fixture
def base(brand):
    return f"/api/brands/{brand['id']}"


def account(client, base, platform, name="kawiarnia", zernio_id="acc1"):
    """Własne konto marki połączone z kontem, które już jest w Zernio."""
    channel = client.post(f"{base}/channels", json={"address": name if platform == "linkedin" else f"@{name}", "role": "own",
                                                    "platform": platform}).json()
    url = f"{base}/channels/{channel['id']}/connection"
    assert client.get(url).json() == []  # zakłada profil marki
    fake_zernio.add_account(zernio_id, platform, name, fake_zernio.state["profiles"][-1]["id"])
    linked = client.put(url, json={"account_id": zernio_id})
    assert linked.json()["zernio_name"] == name
    return channel["id"]


def planned(client, base, platform, kind="graphics", hours=2, media=True):
    """Zatwierdzony i zaplanowany materiał z gotowymi plikami."""
    item = client.post(f"{base}/production", json={"title": "Kwaśne espresso", "format": kind, "platform": platform}).json()
    client.post(f"{base}/production/{item['id']}/approve")
    context = client.app.state.jobs
    with Session(context.engine) as session:
        row = session.get(ProductionItem, item["id"])
        if media and kind in video.VIDEO_FORMATS:
            path = video.folder(context.data_dir, row) / "rolka.mp4"
            session.add(ProductionVideo(item_id=row.id, status="done", video_file=path.name))
        elif media:
            path = graphics.folder(context.data_dir, row) / "g1.png"
            session.add(ProductionImage(item_id=row.id, index=0, status="done", image=path.name))
        if media:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"plik")
        session.commit()
    when = (datetime.now().astimezone() + timedelta(hours=hours)).isoformat()
    overview = client.post(f"{base}/publishing", json={"item_id": item["id"], "platform": platform,
                                                       "scheduled_at": when}).json()
    return next(p for p in overview["items"] if p["item_id"] == item["id"])


def row(client, base, publication):
    return next(p for p in client.get(f"{base}/publishing").json()["items"] if p["id"] == publication["id"])


def tick(client, hours=0.0):
    delivery.check(client.app.state.jobs, datetime.now(UTC) + timedelta(hours=hours))


def sent():
    return [post["body"] for post in fake_zernio.state["posts"].values()]


def test_key_check_and_log_redaction():
    def check(secret):
        return connections.check("zernio", secret, httpx.Client(transport=httpx.MockTransport(fake_youtube.route)))

    fake_zernio.reset()
    assert check("sk_zernio_good").ok and "odrzucony" in check("sk_zly").message
    assert "a" * 20 not in diagnostics.redact("klucz sk_" + "a" * 64)


def test_login_links_account_and_reuses_brand_profile(studio, base):
    channel = studio.post(f"{base}/channels", json={"address": "@kawa", "role": "own", "platform": "instagram"}).json()
    url = f"{base}/channels/{channel['id']}/connection"
    login = studio.post(f"{url}/login").json()
    assert login["url"].startswith("https://instagram.")
    connection = fake_zernio.state["connections"][login["id"]]
    assert connection["redirectUrl"].startswith("http://127.0.0.1:8765/marka/")
    assert studio.get(f"{url}/login/{login['id']}").json()["status"] == "awaiting_authorization"
    fake_zernio.finish_login(login["id"], "acc9", "kawa.testowa")
    assert studio.get(f"{url}/login/{login['id']}").json()["status"] == "connected"
    assert studio.get(f"{base}/channels").json()[0]["zernio_name"] == "kawa.testowa"
    studio.post(f"{url}/login")
    assert len(fake_zernio.state["profiles"]) == 1
    assert studio.get(url).json() == []  # konto jest już w użyciu


def test_login_with_a_choice_of_pages(studio, base):
    channel = studio.post(f"{base}/channels", json={"address": "@kawiarnia", "role": "own", "platform": "facebook"}).json()
    url = f"{base}/channels/{channel['id']}/connection"
    login = studio.post(f"{url}/login").json()
    fake_zernio.state["connections"][login["id"]].update(
        status="awaiting_selection", options=[{"id": "strona-1", "name": "Kawiarnia", "kind": "page", "detail": None}])
    state = studio.get(f"{url}/login/{login['id']}").json()
    assert state["options"] == [{"id": "strona-1", "name": "Kawiarnia", "kind": "page"}]
    assert studio.post(f"{url}/login/{login['id']}", json={"option_id": "strona-1"}).json()["status"] == "connected"
    assert studio.get(f"{base}/channels").json()[0]["zernio_id"] == "acc-strona-1"


def test_one_key_keeps_brands_apart(studio, base, brand_payload):
    """Jeden klucz obsługuje wiele marek: konta i logowania jednej są niewidoczne dla drugiej."""
    account(studio, base, "instagram")
    second = studio.post("/api/brands", json={**brand_payload, "name": "Inna marka"}).json()
    other = f"/api/brands/{second['id']}"
    channel = studio.post(f"{other}/channels", json={"address": "@inna", "role": "own", "platform": "instagram"}).json()
    url = f"{other}/channels/{channel['id']}/connection"
    fake_zernio.add_account("acc2", "instagram", "druga", "prof1")
    assert studio.get(url).json() == []
    assert studio.put(url, json={"account_id": "acc2"}).status_code == 409
    mine = studio.get(f"{base}/channels").json()[0]["id"]
    login = studio.post(f"{base}/channels/{mine}/connection/login").json()["id"]
    fake_zernio.finish_login(login, "acc3", "trzecia")
    assert studio.get(f"{url}/login/{login}").status_code == 409
    publication = planned(studio, base, "instagram")
    fake_zernio.state["accounts"]["acc1"]["profileId"] = "prof2"  # konto trafiło do profilu innej marki
    path = f"{base}/publishing/{publication['id']}/delivery"
    assert "nie należy" in studio.get(path).json()["detail"]
    studio.post(path, json=CONSENT)
    assert sent() == [] and "nie należy" in row(studio, base, publication)["delivery_error"]
    assert studio.post(f"{url}/login/{login}", json={"option_id": "x"}).status_code == 409


def test_nothing_leaves_without_consent(studio, base):
    account(studio, base, "instagram")
    publication = planned(studio, base, "instagram", hours=-1)
    assert publication["connected"]
    publishing.check_due(studio.app.state.jobs, datetime.now(UTC))
    tick(studio)
    studio.get(f"{base}/publishing/{publication['id']}/delivery")
    assert sent() == [] and fake_zernio.state["uploads"] == []


def test_preview_and_publish_now(studio, base):
    account(studio, base, "instagram")
    publication = planned(studio, base, "instagram")
    url = f"{base}/publishing/{publication['id']}/delivery"
    preview = studio.get(url).json()
    assert preview["username"] == "kawiarnia" and len(preview["media"]) == 1 and studio.get(preview["media"][0]).content == b"plik" and preview["kind"] == "photo"
    result = studio.post(url, json=CONSENT)
    assert result.status_code == 202 and row(studio, base, publication)["delivery"] == "waiting"
    body = sent()[0]
    assert body["publishNow"] and body["content"] == preview["caption"]
    assert body["platforms"] == [{"platform": "instagram", "accountId": "acc1",
                                  "platformOptions": {"isAiGenerated": True}}]
    assert fake_zernio.state["uploads"] == [{"type": "image/png", "size": 4}]
    assert studio.post(url, json=CONSENT).status_code == 409 and len(sent()) == 1

    tick(studio)
    assert row(studio, base, publication)["status"] == "planned"
    fake_zernio.settle("published", "https://www.instagram.com/p/ABC/")
    fake_zernio.state["metrics"]["post1"] = {"views": 900, "likes": 40, "shares": None, "reach": 700}
    tick(studio)
    done = row(studio, base, publication)
    assert done["status"] == "published" and done["post_url"] == "https://www.instagram.com/p/ABC/"
    result = studio.get(f"{base}/publishing/results").json()["results"][0]
    assert result["source"] == "zernio" and result["metrics"] == {"views": 900, "likes": 40}


def test_scheduled_post_is_locked_until_withdrawn(studio, base):
    account(studio, base, "linkedin")
    publication = planned(studio, base, "linkedin")
    url = f"{base}/publishing/{publication['id']}"
    studio.post(f"{url}/delivery", json={"when": "scheduled"})
    assert datetime.fromisoformat(sent()[0]["scheduledFor"]) == \
        datetime.fromisoformat(publication["scheduled_at"]).replace(tzinfo=UTC)
    when = {"scheduled_at": datetime.now().astimezone().isoformat()}
    assert studio.patch(url, json=when).status_code == 409 and studio.delete(url).status_code == 409
    assert studio.post(f"{url}/published", json={"post_url": "https://x.pl/1"}).status_code == 409
    assert studio.delete(f"{base}/production/{publication['item_id']}").status_code == 409
    channel = studio.get(f"{base}/channels").json()[0]["id"]
    assert studio.delete(f"{base}/channels/{channel}/connection").status_code == 409
    publishing.check_due(studio.app.state.jobs, datetime.now(UTC) + timedelta(hours=5))
    assert not [n for n in studio.get("/api/notifications").json()["items"] if "Czas na" in n["title"]]

    assert studio.delete(f"{url}/delivery").status_code == 200 and sent() == []
    assert row(studio, base, publication)["delivery"] == ""
    assert studio.delete(f"{base}/channels/{channel}").status_code == 409
    assert studio.delete(f"{base}/channels/{channel}/connection").json()["zernio_id"] == ""
    assert fake_zernio.state["accounts"] == {}
    assert studio.delete(f"{base}/channels/{channel}").status_code == 204


def test_rejection_can_be_sent_again_without_a_duplicate(studio, base):
    account(studio, base, "instagram")
    publication = planned(studio, base, "instagram")
    url = f"{base}/publishing/{publication['id']}/delivery"
    fake_zernio.state["fail_create"] = 400
    studio.post(url, json=CONSENT)
    failed = row(studio, base, publication)
    assert failed["delivery"] == "failed" and "Caption is too long" in failed["delivery_error"]
    fake_zernio.state["fail_create"] = 0
    studio.post(url, json=CONSENT)
    fake_zernio.settle("failed", error="Unsupported aspect ratio")
    tick(studio)
    assert "Unsupported aspect ratio" in row(studio, base, publication)["delivery_error"]
    assert any("Nie opublikowano" in e["title"] for e in studio.get(f"{base}/overview").json()["errors"])
    studio.post(url, json=CONSENT)
    assert len(sent()) == 1 and row(studio, base, publication)["delivery"] == "waiting"


def test_lost_answer_does_not_publish_twice(studio, base):
    account(studio, base, "instagram")
    publication = planned(studio, base, "instagram")
    fake_zernio.state["fail_create"] = 503  # post powstał, ale odpowiedź nie dotarła
    studio.post(f"{base}/publishing/{publication['id']}/delivery", json=CONSENT)
    assert row(studio, base, publication)["delivery"] == "waiting" and len(sent()) == 1

    with Session(studio.app.state.engine) as session:  # Studio zamknięte w trakcie wysyłki
        saved = session.get(Publication, publication["id"])
        saved.delivery, saved.sent_at = "sending", datetime.now(UTC) - timedelta(hours=1)
        session.add(saved)
        session.commit()
    tick(studio)
    assert row(studio, base, publication)["delivery"] == "waiting"
    fake_zernio.state["posts"].clear()
    tick(studio)
    assert "nie ma już w Zernio" in row(studio, base, publication)["delivery_error"]


def test_tiktok_needs_choices_and_ai_photos_go_to_the_inbox(studio, base):
    account(studio, base, "tiktok")
    reel = planned(studio, base, "tiktok", "short_video")
    url = f"{base}/publishing/{reel['id']}/delivery"
    assert [level["key"] for level in studio.get(url).json()["tiktok_privacy"]] == ["PUBLIC_TO_EVERYONE", "SELF_ONLY"]
    assert "kto zobaczy" in studio.post(url, json=CONSENT).json()["detail"]
    hidden = {**CONSENT, "privacy": "SELF_ONLY", "commercial": "brand_content"}
    assert "płatnej współpracy" in studio.post(url, json=hidden).json()["detail"]
    studio.post(url, json={**CONSENT, "privacy": "PUBLIC_TO_EVERYONE", "comments": True})
    options = sent()[0]["platforms"][0]["platformOptions"]
    assert options["allowComment"] and not options["allowDuet"] and options["videoMadeWithAi"]
    assert options["expressConsentGiven"] and options["contentPreviewConfirmed"]

    photo = planned(studio, base, "tiktok")
    studio.post(f"{base}/publishing/{photo['id']}/delivery", json=CONSENT)
    assert sent()[1]["platforms"][0]["platformOptions"] == {"draft": True}
    fake_zernio.settle("published")
    tick(studio)
    waiting = row(studio, base, photo)
    assert waiting["status"] == "planned" and waiting["delivery"] == "draft"
    done = studio.post(f"{base}/publishing/{photo['id']}/published", json={"post_url": "https://www.tiktok.com/@k/photo/1"})
    assert next(p for p in done.json()["items"] if p["id"] == photo["id"])["delivery"] == ""


def test_youtube_and_facebook_options_and_missing_media(studio, base):
    account(studio, base, "youtube", zernio_id="yt")
    account(studio, base, "facebook", zernio_id="fb")
    film = planned(studio, base, "youtube", "long_video")
    studio.post(f"{base}/publishing/{film['id']}/delivery", json={**CONSENT, "visibility": "private"})
    reel = planned(studio, base, "facebook", "short_video")
    studio.post(f"{base}/publishing/{reel['id']}/delivery", json={**CONSENT, "ai_label": False})
    youtube, facebook = (body["platforms"][0]["platformOptions"] for body in sent())
    assert youtube == {"title": "Kwaśne espresso", "visibility": "private", "containsSyntheticMedia": True,
                       "madeForKids": False}
    assert facebook == {"isAiGenerated": False, "contentType": "reel"}
    empty = planned(studio, base, "youtube", "long_video", media=False)
    assert "Wave Studio" in studio.get(f"{base}/publishing/{empty['id']}/delivery").json()["detail"]


def test_account_must_be_connected_and_unambiguous(studio, base):
    publication = planned(studio, base, "instagram")
    url = f"{base}/publishing/{publication['id']}/delivery"
    assert not publication["connected"] and "Połącz konto" in studio.post(url, json=CONSENT).json()["detail"]
    account(studio, base, "instagram", "pierwsze", "a1")
    account(studio, base, "instagram", "drugie", "a2")
    assert not row(studio, base, publication)["connected"]
    studio.delete("/api/integrations/zernio")
    channel = studio.get(f"{base}/channels").json()[0]["id"]
    assert "Integracjach" in studio.get(f"{base}/channels/{channel}/connection").json()["detail"]
