import pytest
from pypdf import PdfReader
from sqlmodel import Session, select

from studio.models import Usage
from tests import fake_claude
from tests.test_discovery import connect  # noqa: F401  ta sama konfiguracja atrap


@pytest.fixture
def url(brand):
    return f"/api/brands/{brand['id']}/reports"


def test_report_needs_claude_and_data(connect, client, url, brand):
    assert client.post(url).status_code == 409
    connect("anthropic")
    response = client.post(url)
    assert response.status_code == 422
    assert "konkurencję" in response.json()["detail"]


def test_report_pdf_has_findings_and_real_numbers(connect, url, brand, tmp_path):
    client = connect("anthropic", "youtube")
    client.post(f"/api/brands/{brand['id']}/channels", json={"address": "@gigant", "role": "competitor", "platform": "youtube"})
    report = client.post(url).json()
    assert report["content"]["ideas"][0]["title"] == "Espresso w 3 krokach"
    assert report["content"]["trends"][0]["links"] == ["https://www.instagram.com/reel/abc/"]
    assert [t["title"] for t in report["content"]["topics"]] == ["Raport branży kawowej 2026"]
    assert report["content"]["data"]["konkurencja"][0]["obserwujący"] == 2000000

    pdf = client.get(f"{url}/{report['id']}/pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    path = tmp_path / "raport.pdf"
    path.write_bytes(pdf.content)
    text = "".join(page.extract_text() for page in PdfReader(path).pages)
    assert "Najważniejsze wnioski" in text
    assert "Analiza trendów" in text
    assert "dopasowanie do marki: 87/100" in text
    assert "Trend dnia".upper() in text and "Tematy i wydarzenia" in text
    assert "Pomysł: Grafika z jedną liczbą" in text
    assert "PRZYPOMNIENIE" in text
    assert "2 000 000" in text
    assert "źle" in text

    listed = client.get(url).json()
    assert listed[0]["summary"].startswith("Konkurencja wygrywa")


def test_broken_answer_is_rejected_logged_and_usage_is_recorded(connect, url, brand, monkeypatch):
    client = connect("anthropic")
    client.post(f"/api/brands/{brand['id']}/channels",
                json={"address": "https://www.instagram.com/kawa.mistrz/", "role": "competitor"})
    monkeypatch.setattr(fake_claude, "broken_report", True)
    response = client.post(url)
    assert response.status_code == 422
    assert "data/logs" in response.json()["detail"]
    assert client.get(url).json() == []
    logs = list((client.app.state.settings.data_dir / "logs").glob("raport-*.txt"))
    assert len(logs) == 1 and "za krótko" in logs[0].read_text(encoding="utf-8")
    with Session(client.app.state.engine) as session:
        usage = session.exec(select(Usage)).all()
    assert [(u.purpose, u.web_searches) for u in usage] == [("analysis_research", 2), ("analysis_report", 0)]


def test_delete_report_removes_file(connect, url, brand, client):
    connect("anthropic")
    client.post(f"/api/brands/{brand['id']}/channels",
                json={"address": "https://www.instagram.com/kawa.mistrz/", "role": "competitor"})
    report = client.post(url).json()
    path = client.app.state.settings.data_dir / report["pdf_file"]
    assert path.exists()
    assert client.delete(f"{url}/{report['id']}").status_code == 204
    assert not path.exists()


def test_api_error_is_explained_and_logged(connect, url, brand, client):
    import httpx

    connect("anthropic")
    client.post(f"/api/brands/{brand['id']}/channels",
                json={"address": "https://www.instagram.com/kawa.mistrz/", "role": "competitor"})
    body = {"type": "error", "error": {"type": "invalid_request_error", "message": "tools.0: unknown tool type"}}
    client.app.state.http = lambda: httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(400, json=body)))
    response = client.post(url)
    assert response.status_code == 422
    assert "unknown tool type" in response.json()["detail"]
    log = next((client.app.state.settings.data_dir / "logs").glob("raport-*.txt")).read_text(encoding="utf-8")
    assert "status: 400" in log and "sk-ant" not in log
