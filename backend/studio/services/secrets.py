"""Szyfrowanie kluczy API kluczem zapisanym lokalnie w folderze danych."""

import os
from pathlib import Path

from cryptography.fernet import Fernet


class SecretBox:
    def __init__(self, key_file: Path):
        if not key_file.exists():
            # Plik od razu tylko dla właściciela (bez chwili, w której inni użytkownicy systemu mogliby go odczytać).
            descriptor = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(Fernet.generate_key())
        self._fernet = Fernet(key_file.read_bytes())

    def seal(self, secret: str) -> str:
        return self._fernet.encrypt(secret.encode()).decode()

    def open(self, sealed: str) -> str:
        return self._fernet.decrypt(sealed.encode()).decode()


def masked(secret: str) -> str:
    return f"…{secret[-4:]}" if len(secret) > 8 else "…"
