import pytest
from fastapi.testclient import TestClient

from studio.config import Settings
from studio.main import create_app
from studio.services import connections
from tests import fake_youtube


@pytest.fixture
def client(tmp_path):
    settings = Settings(data_dir=tmp_path, frontend_dir=tmp_path / "no-frontend", allowed_hosts=("testserver",), scheduler=False)
    app = create_app(settings)
    app.state.jobs.inline = True
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def brand_payload():
    return {
        "name": "Kawa Testowa",
        "niche": "Palarnia kawy speciality i porady parzenia",
        "audience": "Miłośnicy kawy 25–45",
        "tone": "warm",
        "voice_do": "Mów na Ty\nKonkretne przykłady",
        "voice_avoid": "Żargon baristów",
        "colors": {"primary": "#1F3A2E", "accent": "#E0A84B"},
        "platforms": ["instagram", "tiktok"],
        "formats": ["graphics", "short_video"],
    }


@pytest.fixture
def brand(client, brand_payload):
    return client.post("/api/brands", json=brand_payload).json()


@pytest.fixture
def connect(client, monkeypatch):
    """Podłącza wybrane integracje z kluczami, które akceptują atrapy usług."""
    monkeypatch.setattr(connections, "check", lambda provider, secret: connections.CheckResult(True, "Połączono."))
    fake_youtube.install(client.app)

    def _connect(*providers):
        keys = {"youtube": "AIza-good", "anthropic": "sk-ant-good", "openai": "sk-openai-good",
                "higgsfield": "hf-id:hf-secret", "elevenlabs": "el-good-key", "zernio": "sk_zernio_good",
                "recraft": "recraft-good"}
        for provider in providers:
            client.put(f"/api/integrations/{provider}", json={"secret": keys[provider]})
        return client

    return _connect
