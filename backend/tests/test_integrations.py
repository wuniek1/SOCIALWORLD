import httpx

from studio.services import connections


def fake_check(ok):
    return lambda provider, secret: connections.CheckResult(ok, "Połączono." if ok else "Klucz został odrzucony.")


def test_save_key_is_encrypted_and_masked(client, monkeypatch, tmp_path):
    monkeypatch.setattr(connections, "check", fake_check(True))
    view = client.put("/api/integrations/anthropic", json={"secret": "sk-ant-test-1234567890"}).json()
    assert view["status"] == "connected"
    assert view["hint"] == "…7890"
    raw = (tmp_path / "studio.sqlite3").read_bytes()
    assert b"sk-ant-test-1234567890" not in raw


def test_rejected_key_shows_error(client, monkeypatch):
    monkeypatch.setattr(connections, "check", fake_check(False))
    view = client.put("/api/integrations/openai", json={"secret": "sk-wrong-key-000"}).json()
    assert view["status"] == "error"
    assert "odrzucony" in view["message"]


def test_unavailable_provider_and_disconnect(client, monkeypatch):
    monkeypatch.setattr(connections, "check", fake_check(True))
    assert client.put("/api/integrations/vidiq", json={"secret": "token-12345678"}).status_code == 409
    client.put("/api/integrations/youtube", json={"secret": "AIza-test-key-1"})
    assert client.delete("/api/integrations/youtube").status_code == 204
    statuses = {item["provider"]: item["status"] for item in client.get("/api/integrations").json()}
    assert statuses["youtube"] == "not_connected"


def test_check_explains_rejection():
    transport = httpx.MockTransport(lambda request: httpx.Response(401))
    result = connections.check("anthropic", "sk-ant-x", httpx.Client(transport=transport))
    assert not result.ok
    assert "odrzucony" in result.message


def test_check_reports_success():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"data": []}))
    assert connections.check("apify", "apify_api_x", httpx.Client(transport=transport)).ok
