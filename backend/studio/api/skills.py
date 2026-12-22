"""Skille marki: instrukcje skilli z katalogu dla tej marki i własne skille marki."""

from dataclasses import asdict

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from studio.api.deps import BrandDep, SessionDep
from studio.catalog.agents import AGENTS_BY_KEY
from studio.services import skills
from studio.services.skills import SkillError
from studio.services.team import own_of

router = APIRouter(prefix="/api/brands/{brand_id}/skills", tags=["skills"])


class InstructionsIn(BaseModel):
    instructions: str | None = Field(default=None, max_length=4000)


class CustomSkillIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    summary: str = Field(default="", max_length=200)
    instructions: str = Field(min_length=10, max_length=4000)
    agents: list[str] = Field(default_factory=list)


def _list(session: SessionDep, brand_id: str) -> list[dict]:
    return [{**asdict(view), "changed": view.changed} for view in skills.skills_of(session, brand_id)]


def _check_agents(session: SessionDep, brand_id: str, agents: list[str]) -> None:
    known = {*AGENTS_BY_KEY, *(member.agent_key for member in own_of(session, brand_id))}
    unknown = [key for key in agents if key not in known]
    if unknown:
        raise HTTPException(422, f"Nieznane role: {', '.join(unknown)}")


@router.get("")
def list_skills(brand: BrandDep, session: SessionDep) -> list[dict]:
    return _list(session, brand.id)


@router.put("/{key}/instructions")
def set_instructions(key: str, data: InstructionsIn, brand: BrandDep, session: SessionDep) -> list[dict]:
    text = (data.instructions or "").strip() or None
    try:
        skills.set_instructions(session, brand.id, key, text)
    except SkillError as error:
        raise HTTPException(404, str(error)) from error
    session.commit()
    return _list(session, brand.id)


@router.post("", status_code=status.HTTP_201_CREATED)
def add_skill(data: CustomSkillIn, brand: BrandDep, session: SessionDep) -> list[dict]:
    _check_agents(session, brand.id, data.agents)
    skills.add_custom(session, brand.id, data.name.strip(), data.summary.strip(), data.instructions.strip(), data.agents)
    session.commit()
    return _list(session, brand.id)


@router.put("/{key}")
def update_skill(key: str, data: CustomSkillIn, brand: BrandDep, session: SessionDep) -> list[dict]:
    _check_agents(session, brand.id, data.agents)
    try:
        skills.update_custom(session, brand.id, key, data.name.strip(), data.summary.strip(), data.instructions.strip(),
                             data.agents)
    except SkillError as error:
        raise HTTPException(404, str(error)) from error
    session.commit()
    return _list(session, brand.id)


@router.delete("/{key}")
def delete_skill(key: str, brand: BrandDep, session: SessionDep) -> list[dict]:
    try:
        skills.remove_custom(session, brand.id, key)
    except SkillError as error:
        raise HTTPException(404, str(error)) from error
    session.commit()
    return _list(session, brand.id)
