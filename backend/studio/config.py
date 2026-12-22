"""Ustawienia aplikacji czytane ze zmiennych środowiskowych."""

import os
from dataclasses import dataclass
from pathlib import Path

LOCAL_HOSTS = ("127.0.0.1", "localhost")
LOCAL_URL = "http://127.0.0.1:8765"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    frontend_dir: Path
    allowed_hosts: tuple[str, ...] = LOCAL_HOSTS
    public_url: str = LOCAL_URL  # adres Studia w przeglądarce: tu wraca się z logowania w serwisie
    scheduler: bool = True

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'studio.sqlite3'}"

    @property
    def secret_key_file(self) -> Path:
        return self.data_dir / "secret.key"


def load_settings() -> Settings:
    root = Path(__file__).resolve().parents[2]
    data_dir = Path(os.environ.get("STUDIO_DATA_DIR", root / "data"))
    frontend_dir = Path(os.environ.get("STUDIO_FRONTEND_DIR", root / "frontend" / "dist"))
    data_dir.mkdir(parents=True, exist_ok=True)
    return Settings(data_dir=data_dir, frontend_dir=frontend_dir,
                    public_url=os.environ.get("STUDIO_PUBLIC_URL", LOCAL_URL).rstrip("/"))
