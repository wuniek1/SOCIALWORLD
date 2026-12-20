"""Szyfrowanie kluczy API kluczem zapisanym lokalnie w folderze danych."""

from pathlib import Path

from cryptography.fernet import Fernet


class SecretBox:
    def __init__(self, key_file: Path):
        if not key_file.exists():
            key_file.write_bytes(Fernet.generate_key())
            key_file.chmod(0o600)
        self._fernet = Fernet(key_file.read_bytes())

    def seal(self, secret: str) -> str:
        return self._fernet.encrypt(secret.encode()).decode()

    def open(self, sealed: str) -> str:
        return self._fernet.decrypt(sealed.encode()).decode()


def masked(secret: str) -> str:
    return f"…{secret[-4:]}" if len(secret) > 8 else "…"
