import httpx
import pytest

from studio.security import public_https
from studio.services import higgsfield
from studio.services.secrets import SecretBox


def test_foreign_page_cannot_change_data(client):
    evil = {"Origin": "https://zla-strona.example"}
    assert client.put("/api/profile", json={"name": "Hacker"}, headers=evil).status_code == 403
    assert client.post("/api/import", files={"file": ("a.zip", b"PK", "application/zip")}, headers=evil).status_code == 403
    assert client.post("/api/notifications/read", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.post("/api/notifications/read", headers={"Origin": "null"}).status_code == 403
    assert client.get("/api/profile", headers=evil).status_code == 200  # odczyt chroni przeglądarka (brak CORS)

    own = {"Origin": "http://testserver", "Sec-Fetch-Site": "same-origin"}
    assert client.put("/api/profile", json={"name": "Adam"}, headers=own).json() == {"name": "Adam"}
    assert client.put("/api/profile", json={"name": "Ewa"}).status_code == 200  # bez przeglądarki (np. skrypt)


def test_every_response_has_security_headers_and_no_api_docs(client):
    response = client.get("/api/health")
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert client.get("/docs").status_code == 404 and client.get("/openapi.json").status_code == 404


@pytest.mark.parametrize(("url", "allowed"), [
    ("https://cdn.example.com/clip.mp4", True),
    ("http://cdn.example.com/clip.mp4", False),
    ("https://127.0.0.1/clip.mp4", False),
    ("https://192.168.1.10/clip.mp4", False),
    ("https://[::1]/clip.mp4", False),
    ("https://localhost/clip.mp4", False),
    ("https://router.local/clip.mp4", False),
    ("file:///etc/passwd", False),
])
def test_provider_files_only_from_public_https(url, allowed):
    assert public_https(url) is allowed


def test_clip_download_rejects_redirect_to_local_network_and_oversized_files(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/redirect":
            return httpx.Response(302, headers={"location": "https://10.0.0.5/secret"})
        return httpx.Response(200, content=b"x" * 2048)

    client = higgsfield.HiggsfieldClient("id:secret", httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(higgsfield.HiggsfieldError, match="nieprawidłowy adres"):
        client.download("https://cdn.example.com/redirect")
    monkeypatch.setattr(higgsfield, "MAX_CLIP_BYTES", 1024)
    with pytest.raises(higgsfield.HiggsfieldError, match="większy"):
        client.download("https://cdn.example.com/clip.mp4")


def test_secret_key_file_is_private(tmp_path):
    key = tmp_path / "secret.key"
    box = SecretBox(key)
    assert key.stat().st_mode & 0o077 == 0
    assert box.open(box.seal("sk-test")) == "sk-test"


def test_diagnostic_logs_hide_keys(tmp_path):
    from studio.services import diagnostics

    path = diagnostics.save(tmp_path, "test", 'x-api-key: sk-ant-api03-ABCDEFGHIJ\nAuthorization: Bearer abcdefghijklmnop\n'
                                              '{"api_key": "hf-secret-123456"} model: claude-sonnet https://s.example/up?sig=TAJNEPODPIS1')
    text = path.read_text(encoding="utf-8")
    assert "ABCDEFGHIJ" not in text and "abcdefghijklmnop" not in text and "hf-secret-123456" not in text and "TAJNEPODPIS" not in text
    assert "model: claude-sonnet" in text
