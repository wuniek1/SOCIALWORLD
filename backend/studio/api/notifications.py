"""Powiadomienia: najnowsze, licznik nieprzeczytanych i oznaczanie jako przeczytane."""

from fastapi import APIRouter, Query

from studio.api.deps import SessionDep
from studio.services import notifications

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def recent(session: SessionDep, after: int = Query(default=0, ge=0)) -> dict:
    return notifications.recent(session, after)


@router.post("/read")
def mark_read(session: SessionDep) -> dict:
    notifications.mark_read(session)
    session.commit()
    return notifications.recent(session)
