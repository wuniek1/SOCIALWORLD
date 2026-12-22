import io
import zipfile
from datetime import datetime, timedelta

import pytest
from sqlmodel import Session

from studio.models import Channel, ProductionItem, Video
from studio.services import publishing


@pytest.fixture
def ready(connect, brand):
    client = connect("anthropic")
    base = f"/api/brands/{brand['id']}"
    item = client.post(f"{base}/production", json={"title": "Kwaśne espresso", "format": "graphics",
                                                   "platform": "instagram"}).json()
    client.post(f"{base}/production/{item['id']}/approve")
    return client, base, item


def test_schedule_remind_publish_and_package(ready, brand):
    client, base, item = ready
    url = f"{base}/publishing"
    overview = client.get(url).json()
    assert [r["id"] for r in overview["ready"]] == [item["id"]] and overview["items"] == []
    when = (datetime.now().astimezone() + timedelta(hours=2)).isoformat()
    assert client.post(url, json={"item_id": item["id"], "platform": "myspace", "scheduled_at": when}).status_code == 422
    overview = client.post(url, json={"item_id": item["id"], "platform": "instagram", "scheduled_at": when}).json()
    planned = overview["items"][0]
    assert planned["status"] == "planned" and not planned["overdue"] and overview["ready"] == []
    assert "#" in planned["caption"]

    publishing.check_due(client.app.state.jobs, datetime.now().astimezone())
    assert not [n for n in client.get("/api/notifications").json()["items"] if n["kind"] == "publishing"]
    publishing.check_due(client.app.state.jobs, datetime.now().astimezone() + timedelta(hours=3))
    publishing.check_due(client.app.state.jobs, datetime.now().astimezone() + timedelta(hours=4))
    notes = [n for n in client.get("/api/notifications").json()["items"] if n["kind"] == "publishing"]
    assert len(notes) == 1 and notes[0]["title"] == "Czas na publikację: Kwaśne espresso"

    archive = zipfile.ZipFile(io.BytesIO(client.get(f"{url}/package/{item['id']}").content))
    assert "opis.txt" in archive.namelist() and "AI" in archive.read("opis.txt").decode()

    assert client.post(f"{url}/{planned['id']}/published", json={"post_url": "nie-adres"}).status_code == 422
    done = client.post(f"{url}/{planned['id']}/published",
                       json={"post_url": "https://www.instagram.com/p/ABC123/"}).json()["items"][0]
    assert done["status"] == "published"
    progress = {s["key"]: s["state"] for s in client.get(base).json()["progress"]}
    assert progress["publishing"] == "done"


def test_results_from_account_data_and_manual_metrics(ready, brand):
    client, base, item = ready
    url = f"{base}/publishing"
    when = datetime.now().astimezone().isoformat()
    first = client.post(url, json={"item_id": item["id"], "platform": "instagram", "scheduled_at": when}).json()
    publication = first["items"][0]["id"]
    client.post(f"{url}/{publication}/published", json={"post_url": "https://www.instagram.com/p/ABC123/"})
    with Session(client.app.state.engine) as session:
        account = Channel(brand_id=brand["id"], platform="instagram", role="own", external_id="kawa")
        session.add(account)
        session.commit()
        for code, views in (("ABC123", 9000), ("X1", 3000), ("X2", 3000)):
            session.add(Video(channel_id=account.id, external_id=code, title=code, views=views, kind="reel",
                              published_at=datetime.now().astimezone(), url=f"https://www.instagram.com/p/{code}/"))
        session.commit()
    row = client.get(f"{url}/results").json()["results"][0]
    assert row["source"] == "account" and row["metrics"]["views"] == 9000 and row["vs_median"] == 3.0

    second = client.post(f"{base}/production", json={"title": "Mielenie", "format": "graphics",
                                                     "platform": "tiktok"}).json()
    client.post(f"{base}/production/{second['id']}/approve")
    added = client.post(url, json={"item_id": second["id"], "platform": "tiktok", "scheduled_at": when}).json()
    other = next(p["id"] for p in added["items"] if p["item_id"] == second["id"])
    client.post(f"{url}/{other}/published", json={"post_url": "https://www.tiktok.com/@kawa/video/1"})
    rows = client.put(f"{url}/{other}/metrics", json={"views": 1200, "likes": 80}).json()["results"]
    manual = next(r for r in rows if r["id"] == other)
    assert manual["source"] == "manual" and manual["metrics"] == {"views": 1200, "likes": 80}

    insights = client.post(f"{url}/insights").json()
    assert insights["insights"][0]["text"].startswith("Karuzele") and insights["model"] == "Claude"
    assert insights["insights"][0]["evidence"] == 0  # świeże publikacje jeszcze niczego nie dowodzą
    costs = {p["key"]: p["spent"] for p in client.get("/api/costs").json()["purposes"]}
    assert costs["publishing_insights"] > 0


def test_insights_need_two_results_and_deleting_item_removes_publications(ready, brand):
    client, base, item = ready
    assert "od 2 opublikowanych" in client.post(f"{base}/publishing/insights").json()["detail"]
    when = datetime.now().astimezone().isoformat()
    client.post(f"{base}/publishing", json={"item_id": item["id"], "platform": "instagram", "scheduled_at": when})
    assert client.delete(f"{base}/production/{item['id']}").status_code == 204
    assert client.get(f"{base}/publishing").json()["items"] == []
    with Session(client.app.state.engine) as session:
        assert session.get(ProductionItem, item["id"]) is None


def test_schedule_for_account_outside_the_list(ready):
    client, base, item = ready
    blog = client.post(f"{base}/channels", json={"address": "https://blog.example.pl", "role": "own",
                                                 "platform": "other", "name": "Blog"}).json()
    url = f"{base}/publishing"
    when = (datetime.now().astimezone() + timedelta(minutes=5)).isoformat()
    payload = {"item_id": item["id"], "platform": "other", "scheduled_at": when}
    assert "Wybierz konto" in client.post(url, json=payload).json()["detail"]
    overview = client.post(url, json={**payload, "channel_id": blog["id"]}).json()
    assert overview["accounts"]["other"] == [{"id": blog["id"], "title": "Blog"}]
    planned = overview["items"][0]
    assert planned["place"] == "Blog"
    assert client.get("/api/welcome").json()["upcoming"][0]["place"] == "Blog"
    client.post(f"{url}/{planned['id']}/published", json={"post_url": "https://blog.example.pl/espresso"})
    client.put(f"{url}/{planned['id']}/metrics", json={"views": 120})
    result = client.get(f"{url}/results").json()["results"][0]
    assert result["place"] == "Blog" and result["metrics"] == {"views": 120}
