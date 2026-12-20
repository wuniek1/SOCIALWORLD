"""Centrum integracji: zapis kluczy (zaszyfrowanych), test połączenia, odłączenie."""

from fastapi import APIRouter, HTTPException, status

from studio.api.deps import SecretBoxDep, SessionDep
from studio.catalog.integrations import PROVIDERS, PROVIDERS_BY_KEY
from studio.models import Credential, now
from studio.schemas import CredentialIn
from studio.services import connections
from studio.services.secrets import SecretBox, masked

router = APIRouter(prefix="/api/integrations", tags=["integrations"])


def _view(provider_key: str, credential: Credential | None, box: SecretBox) -> dict:
    if credential is None:
        return {"provider": provider_key, "status": "not_connected", "message": "", "hint": "", "checked_at": None}
    return {
        "provider": provider_key,
        "status": credential.status,
        "message": credential.message,
        "hint": masked(box.open(credential.secret)),
        "checked_at": credential.checked_at,
    }


def _run_check(credential: Credential, box: SecretBox) -> None:
    result = connections.check(credential.provider, box.open(credential.secret))
    credential.status = "connected" if result.ok else "error"
    credential.message = result.message
    credential.checked_at = now()


def _available(provider_key: str) -> None:
    provider = PROVIDERS_BY_KEY.get(provider_key)
    if provider is None:
        raise HTTPException(404, "Nie ma takiej integracji.")
    if not provider.available:
        raise HTTPException(409, f"{provider.name} będzie dostępny w kolejnej wersji.")


@router.get("")
def list_integrations(session: SessionDep, box: SecretBoxDep) -> list[dict]:
    return [_view(provider.key, session.get(Credential, provider.key), box) for provider in PROVIDERS]


@router.put("/{provider_key}")
def save_key(provider_key: str, data: CredentialIn, session: SessionDep, box: SecretBoxDep) -> dict:
    _available(provider_key)
    credential = session.get(Credential, provider_key) or Credential(provider=provider_key, secret="")
    credential.secret = box.seal(data.secret)
    _run_check(credential, box)
    session.add(credential)
    session.commit()
    return _view(provider_key, credential, box)


@router.post("/{provider_key}/check")
def check_key(provider_key: str, session: SessionDep, box: SecretBoxDep) -> dict:
    _available(provider_key)
    credential = session.get(Credential, provider_key)
    if credential is None:
        raise HTTPException(404, "Najpierw wpisz klucz.")
    _run_check(credential, box)
    session.add(credential)
    session.commit()
    return _view(provider_key, credential, box)


@router.delete("/{provider_key}", status_code=status.HTTP_204_NO_CONTENT)
def disconnect(provider_key: str, session: SessionDep) -> None:
    credential = session.get(Credential, provider_key)
    if credential is not None:
        session.delete(credential)
        session.commit()
