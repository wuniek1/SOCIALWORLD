from datetime import timedelta

import pytest
from pypdf import PdfReader
from sqlmodel import Session, select

from studio.models import Report, Usage, now
from tests import fake_claude


def stored(client, report_id) -> Report:
    with Session(client.app.state.engine) as session:
        return session.get(Report, report_id)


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
    response = client.post(url)
    assert response.status_code == 202
    report = response.json()
    assert report["status"] == "done"
    content = stored(client, report["id"]).content
    assert content["ideas"][0]["title"] == "Espresso w 3 krokach"
    assert content["trends"][0]["links"] == ["https://www.instagram.com/reel/abc/"]
    assert [t["title"] for t in content["topics"]] == ["Raport branży kawowej 2026"]
    assert content["data"]["konkurencja"][0]["obserwujący"] == 2000000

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
    report = client.post(url).json()
    assert report["status"] == "failed" and "data/logs" in report["error"]
    assert client.get(f"{url}/{report['id']}/pdf").status_code == 404
    assert client.delete(f"{url}/{report['id']}").status_code == 204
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
    path = client.app.state.settings.data_dir / stored(client, report["id"]).pdf_file
    assert path.exists()
    assert client.delete(f"{url}/{report['id']}").status_code == 204
    assert not path.exists()


def test_api_error_is_explained_and_logged(connect, url, brand, client):
    import httpx

    connect("anthropic")
    client.post(f"/api/brands/{brand['id']}/channels",
                json={"address": "https://www.instagram.com/kawa.mistrz/", "role": "competitor"})
    body = {"type": "error", "error": {"type": "invalid_request_error", "message": "tools.0: unknown tool type"}}
    client.app.state.http = lambda: httpx.Client(transport=httpx.MockTransport(lambda _request: httpx.Response(400, json=body)))
    report = client.post(url).json()
    assert report["status"] == "failed" and "unknown tool type" in report["error"]
    log = next((client.app.state.settings.data_dir / "logs").glob("raport-*.txt")).read_text(encoding="utf-8")
    assert "status: 400" in log and "sk-ant" not in log


def test_only_one_report_at_a_time_and_stale_runs_fail(connect, url, brand, client):
    connect("anthropic")
    client.post(f"/api/brands/{brand['id']}/channels",
                json={"address": "https://www.instagram.com/kawa.mistrz/", "role": "competitor"})
    with Session(client.app.state.engine) as session:
        session.add(Report(brand_id=brand["id"], title="Trwa", status="running"))
        session.commit()
    assert "już powstaje" in client.post(url).json()["detail"]
    with Session(client.app.state.engine) as session:
        running = session.exec(select(Report)).first()
        running.created_at = now() - timedelta(hours=1)
        session.add(running)
        session.commit()
    listed = client.get(url).json()
    assert listed[0]["status"] == "failed" and "zamknięte" in listed[0]["error"]


def test_report_opens_in_the_app_without_source_data(connect, url, brand):
    client = connect("anthropic")
    client.post(f"/api/brands/{brand['id']}/channels",
                json={"address": "https://www.instagram.com/kawa.mistrz/", "role": "competitor"})
    report = client.post(url).json()
    content = client.get(f"{url}/{report['id']}").json()
    assert content["ideas"][0]["title"] == "Espresso w 3 krokach"
    assert "data" not in content
    assert client.get(f"{url}/9999").status_code == 404
    with Session(client.app.state.engine) as session:
        failed = Report(brand_id=brand["id"], title="Nieudany", status="failed")
        session.add(failed)
        session.commit()
        failed_id = failed.id
    assert client.get(f"{url}/{failed_id}").status_code == 409
