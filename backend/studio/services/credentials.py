"""Odczyt podłączonych kluczy, wspólny dla zapytań API i zadań w tle."""

from sqlmodel import Session

from studio.models import Credential
from studio.services.secrets import SecretBox


def connected_secret(session: Session, box: SecretBox, provider: str) -> str | None:
    credential = session.get(Credential, provider)
    if credential is None or credential.status != "connected":
        return None
    return box.open(credential.secret)
