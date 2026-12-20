"""Zespół marki: lista agentów, dodawanie ról z katalogu i zmiana ustawień."""

from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from studio.api.deps import BrandDep, SessionDep
from studio.catalog.agents import AGENTS_BY_KEY
from studio.models import TeamMember
from studio.schemas import TeamMemberUpdate
from studio.services import team

router = APIRouter(prefix="/api/brands/{brand_id}/team", tags=["team"])


def _member(session: SessionDep, brand_id: str, agent_key: str) -> TeamMember:
    member = session.exec(
        select(TeamMember).where(TeamMember.brand_id == brand_id, TeamMember.agent_key == agent_key)
    ).first()
    if member is None:
        raise HTTPException(404, "Tego agenta nie ma w zespole marki.")
    return member


@router.get("")
def list_team(brand: BrandDep, session: SessionDep) -> list[TeamMember]:
    return team.team_of(session, brand.id)


@router.post("/{agent_key}", status_code=status.HTTP_201_CREATED)
def add_agent(agent_key: str, brand: BrandDep, session: SessionDep) -> TeamMember:
    if agent_key not in AGENTS_BY_KEY:
        raise HTTPException(404, "Nie ma takiej roli w katalogu.")
    existing = session.exec(
        select(TeamMember).where(TeamMember.brand_id == brand.id, TeamMember.agent_key == agent_key)
    ).first()
    if existing:
        raise HTTPException(409, "Ten agent jest już w zespole.")
    member = team.add_member(session, brand.id, agent_key)
    session.commit()
    session.refresh(member)
    return member


@router.patch("/{agent_key}")
def update_agent(agent_key: str, change: TeamMemberUpdate, brand: BrandDep, session: SessionDep) -> TeamMember:
    member = _member(session, brand.id, agent_key)
    try:
        team.update_member(session, member, change)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    session.commit()
    session.refresh(member)
    return member


@router.post("/{agent_key}/reset")
def reset_agent(agent_key: str, brand: BrandDep, session: SessionDep) -> TeamMember:
    member = team.reset_member(session, _member(session, brand.id, agent_key))
    session.commit()
    session.refresh(member)
    return member
