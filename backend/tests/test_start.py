import socket

import pytest
from fastapi.testclient import TestClient

from studio import __main__ as start
from studio.config import Settings
from studio.main import create_app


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
