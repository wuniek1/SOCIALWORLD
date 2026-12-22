import socket
import threading
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from studio import __main__ as start
from studio.config import Settings
from studio.main import create_app
from studio.services import jobs


def test_second_start_says_that_studio_is_already_open(monkeypatch):
    with socket.socket() as busy:
        busy.bind((start.HOST, 0))
        busy.listen()
        monkeypatch.setattr(start, "PORT", busy.getsockname()[1])
        with pytest.raises(SystemExit, match="jest zajęty"):
            start.main()


def test_browser_does_not_keep_the_old_screen(tmp_path):
    (tmp_path / "dist" / "assets").mkdir(parents=True)
    (tmp_path / "dist" / "index.html").write_text("Studio", encoding="utf-8")
    app = create_app(Settings(data_dir=tmp_path, frontend_dir=tmp_path / "dist", allowed_hosts=("testserver",), scheduler=False))
    response = TestClient(app).get("/marka/1")
    assert response.text == "Studio" and response.headers["cache-control"] == "no-store"


def test_open_browser_tab_does_not_hold_the_shutdown(client, brand):
    """Strumień zmian trwa bez końca, więc przy Ctrl+C kończy go samo Studio, a nie zamknięcie karty."""
    client.app.state.stopping.set()
    assert client.get(f"/api/brands/{brand['id']}/stream").status_code == 200


def test_shutdown_waits_for_jobs_in_progress(capsys):
    done = threading.Event()
    jobs.launch(SimpleNamespace(inline=False), lambda _context: (time.sleep(0.2), done.set()))
    start.finish_jobs()
    assert done.is_set() and "zadania w toku: 1" in capsys.readouterr().out
    start.finish_jobs()
    assert capsys.readouterr().out == ""
