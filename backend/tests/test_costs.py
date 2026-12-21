import pytest
from sqlmodel import Session, select

from studio.models import Usage
from tests import fake_apify


def add_usage(client, brand_id, **values):
    with Session(client.app.state.engine) as session:
        session.add(Usage(brand_id=brand_id, agent_key="trend_analyst", **values))
        session.commit()


def test_cost_per_provider_uses_price_table(client, brand):
    add_usage(client, brand["id"], provider="anthropic", model="claude-sonnet-5-5", purpose="topics_research",
              input_tokens=1_000_000, output_tokens=100_000, web_searches=8)
    add_usage(client, brand["id"], provider="openai", model="gpt-6.3-astra", purpose="topics_verification",
              input_tokens=10_000, output_tokens=2_000, web_searches=3)
    add_usage(client, brand["id"], provider="openai", model="gpt-6-astra", purpose="topics_verification",
              input_tokens=10_000, output_tokens=2_000)  # wcześniejszy model liczy się po swojej cenie
    add_usage(client, brand["id"], provider="apify", model="tiktok", purpose="sync", units=40)
    add_usage(client, brand["id"], provider="youtube", model="", purpose="discovery", units=204)

    summary = client.get("/api/costs").json()
    providers = {p["key"]: p["spent"] for p in summary["providers"]}
    assert providers["anthropic"] == pytest.approx(2 + 1 + 0.08)
    assert providers["openai"] == pytest.approx((0.08 + 0.08 + 0.03) + (0.1 + 0.1))
    assert providers["apify"] == pytest.approx(0.2)
    assert providers["youtube"] == 0
    assert summary["total"] == pytest.approx(3.08 + 0.39 + 0.2)
    assert summary["youtube_units_today"] == 204
    assert summary["brands"][0]["state"] == "no_limit"


def test_price_override_and_reset(client):
    prices = client.put("/api/costs/prices/apify:tiktok", json={"usd": 4.0}).json()["prices"]
    tiktok = next(p for p in prices if p["key"] == "apify:tiktok")
    assert (tiktok["usd"], tiktok["changed"]) == (4.0, True)
    prices = client.put("/api/costs/prices/apify:tiktok", json={"usd": None}).json()["prices"]
    assert next(p for p in prices if p["key"] == "apify:tiktok")["changed"] is False
    assert client.put("/api/costs/prices/nieznana", json={"usd": 1}).status_code == 404


def test_budget_warning_and_blocking(connect, brand):
    client = connect("anthropic")
    client.put(f"/api/brands/{brand['id']}/budget", json={"monthly_usd": 1.0})
    add_usage(client, brand["id"], provider="anthropic", model="claude-sonnet-5-5", purpose="x",
              output_tokens=85_000)
    assert client.get("/api/costs").json()["brands"][0]["state"] == "warning"

    add_usage(client, brand["id"], provider="anthropic", model="claude-sonnet-5-5", purpose="x",
              output_tokens=20_000)
    for path in ("topics/run", "reports", "discovery/run"):
        response = client.post(f"/api/brands/{brand['id']}/{path}")
        assert response.status_code == 409, path
        assert "budżet" in response.json()["detail"]

    client.put(f"/api/brands/{brand['id']}/budget", json={"monthly_usd": None})
    assert client.post(f"/api/brands/{brand['id']}/topics/run").status_code == 202


def test_youtube_and_apify_usage_is_recorded(connect, brand):
    client = connect("youtube")
    client.put("/api/integrations/apify", json={"secret": "apify_api_good"})
    fake_apify.calls.clear()
    url = f"/api/brands/{brand['id']}/channels"
    client.post(url, json={"address": "@kawatestowa", "role": "own", "platform": "youtube"})
    client.post(url, json={"address": "https://www.tiktok.com/@barista.ola", "role": "competitor"})
    client.post(f"{url}/sync")
    with Session(client.app.state.engine) as session:
        rows = [(u.provider, u.purpose, u.model, u.units) for u in session.exec(select(Usage)).all()]
    assert ("youtube", "channel_add", "", 3) in rows
    assert ("youtube", "sync", "", 3) in rows
    assert ("apify", "sync", "tiktok", 3) in rows
