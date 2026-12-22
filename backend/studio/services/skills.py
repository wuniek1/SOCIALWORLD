"""Skille marki: katalog Studio z instrukcjami zmienionymi dla marki oraz własne skille marki."""

import re
from dataclasses import dataclass

from sqlmodel import Session, select

from studio.catalog.agents import OWN_PREFIX
from studio.catalog.skills import SKILLS, SKILLS_BY_KEY
from studio.models import BrandSkill, ChangeLog, TeamMember, now


class SkillError(ValueError):
    """Komunikat dla użytkownika."""


@dataclass(frozen=True)
class BrandSkillView:
    key: str
    name: str
    summary: str
    instructions: str
    default_instructions: str
    custom: bool
    agents: tuple[str, ...]

    @property
    def changed(self) -> bool:
        return not self.custom and self.instructions != self.default_instructions


def _rows(session: Session, brand_id: str) -> dict[str, BrandSkill]:
    return {row.key: row for row in session.exec(select(BrandSkill).where(BrandSkill.brand_id == brand_id)).all()}


def skills_of(session: Session, brand_id: str) -> list[BrandSkillView]:
    rows = _rows(session, brand_id)
    views = []
    for skill in SKILLS:
        row = rows.get(skill.key)
        views.append(BrandSkillView(skill.key, skill.name, skill.summary,
                                    row.instructions if row else skill.instructions, skill.instructions, False,
                                    skill.agents))
    views += [BrandSkillView(row.key, row.name, row.summary, row.instructions, "", True, ())
              for row in rows.values() if row.custom]
    return views


def by_key(session: Session, brand_id: str) -> dict[str, BrandSkillView]:
    return {view.key: view for view in skills_of(session, brand_id)}


def custom_key(name: str, taken: set[str]) -> str:
    """Klucz własnego skilla albo własnego agenta marki."""
    table = str.maketrans("ąćęłńóśźż", "acelnoszz")
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower().translate(table)).strip("-")[:30] or "nowy"
    key, number = f"{OWN_PREFIX}{slug}", 2
    while key in taken:
        key, number = f"{OWN_PREFIX}{slug}-{number}", number + 1
    return key


def set_instructions(session: Session, brand_id: str, key: str, instructions: str | None) -> None:
    """Instrukcja skilla z katalogu dla tej marki; None przywraca instrukcję Studio."""
    if key not in SKILLS_BY_KEY:
        raise SkillError("Nie ma takiego skilla w katalogu.")
    row = _rows(session, brand_id).get(key)
    if instructions is None or instructions == SKILLS_BY_KEY[key].instructions:
        if row:
            session.delete(row)
    else:
        row = row or BrandSkill(brand_id=brand_id, key=key)
        row.instructions, row.updated_at = instructions, now()
        session.add(row)
    session.add(ChangeLog(brand_id=brand_id, area="skills", summary=f"Instrukcja skilla: {SKILLS_BY_KEY[key].name}"))


def add_custom(session: Session, brand_id: str, name: str, summary: str, instructions: str,
               agents: list[str], key: str = "") -> BrandSkill:
    taken = set(_rows(session, brand_id)) | set(SKILLS_BY_KEY)
    row = BrandSkill(brand_id=brand_id, key=key if key and key not in taken else custom_key(name, taken), custom=True,
                     name=name, summary=summary, instructions=instructions)
    session.add(row)
    for member in _members(session, brand_id, agents):
        member.skills = [*member.skills, row.key]
        session.add(member)
    session.add(ChangeLog(brand_id=brand_id, area="skills", summary=f"Własny skill: {name}"))
    return row


def update_custom(session: Session, brand_id: str, key: str, name: str, summary: str, instructions: str,
                  agents: list[str]) -> BrandSkill:
    row = _custom(session, brand_id, key)
    row.name, row.summary, row.instructions, row.updated_at = name, summary, instructions, now()
    session.add(row)
    for member in _members(session, brand_id):
        has = key in member.skills
        if (member.agent_key in agents) != has:
            member.skills = [*member.skills, key] if not has else [s for s in member.skills if s != key]
            session.add(member)
    return row


def remove_custom(session: Session, brand_id: str, key: str) -> None:
    row = _custom(session, brand_id, key)
    for member in _members(session, brand_id):
        if key in member.skills:
            member.skills = [s for s in member.skills if s != key]
            session.add(member)
    session.delete(row)
    session.add(ChangeLog(brand_id=brand_id, area="skills", summary=f"Usunięto własny skill: {row.name}"))


def _custom(session: Session, brand_id: str, key: str) -> BrandSkill:
    row = _rows(session, brand_id).get(key)
    if row is None or not row.custom:
        raise SkillError("Nie ma takiego własnego skilla.")
    return row


def _members(session: Session, brand_id: str, agents: list[str] | None = None) -> list[TeamMember]:
    query = select(TeamMember).where(TeamMember.brand_id == brand_id)
    if agents is not None:
        query = query.where(TeamMember.agent_key.in_(agents))
    return list(session.exec(query).all())
