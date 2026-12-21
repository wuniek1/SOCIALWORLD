"""Zespół marki: dobór składu startowego i zmiany ustawień agentów."""

from sqlmodel import Session, select

from studio.catalog.agents import AGENTS, AGENTS_BY_KEY, COLLABORATIVE, Agent
from studio.models import Brand, ChangeLog, TeamMember, now
from studio.schemas import TeamMemberUpdate
from studio.services import skills


def starter_agents(formats: list[str]) -> list[Agent]:
    """Rdzeń zawsze, pozostałe role tylko przy formatach, które marka produkuje."""
    chosen = set(formats)
    return [agent for agent in AGENTS if agent.core or agent.formats & chosen]


def _member_for(brand_id: str, agent: Agent, origin: str) -> TeamMember:
    return TeamMember(
        brand_id=brand_id,
        agent_key=agent.key,
        collaboration=agent.collaboration,
        skills=list(agent.skills),
        origin=origin,
    )


def create_starter_team(session: Session, brand: Brand) -> None:
    agents = starter_agents(brand.formats)
    for agent in agents:
        session.add(_member_for(brand.id, agent, "starter"))
    session.add(ChangeLog(brand_id=brand.id, area="team", summary=f"Zespół startowy: {len(agents)} agentów"))


def team_of(session: Session, brand_id: str) -> list[TeamMember]:
    members = session.exec(select(TeamMember).where(TeamMember.brand_id == brand_id)).all()
    order = {agent.key: index for index, agent in enumerate(AGENTS)}
    return sorted(members, key=lambda member: order.get(member.agent_key, len(order)))


def add_member(session: Session, brand_id: str, agent_key: str) -> TeamMember:
    agent = AGENTS_BY_KEY[agent_key]
    member = _member_for(brand_id, agent, "user")
    session.add(member)
    session.add(ChangeLog(brand_id=brand_id, area="team", summary=f"Dodano: {agent.name}"))
    return member


def update_member(session: Session, member: TeamMember, change: TeamMemberUpdate) -> TeamMember:
    agent = AGENTS_BY_KEY[member.agent_key]
    if change.enabled is False and agent.core:
        raise ValueError(f"{agent.name} należy do rdzenia zespołu i pracuje zawsze.")
    values = change.model_dump(exclude_none=True)
    if values.get("collaboration", "single") != "single" and member.agent_key not in COLLABORATIVE:
        raise ValueError(f"{agent.name} pracuje pojedynczo: sposób pracy wybierasz dla Scenarzysty i Copywritera.")
    if "skills" in values:
        unknown = set(values["skills"]) - set(skills.by_key(session, member.brand_id))
        if unknown:
            raise ValueError(f"Nieznane skille: {', '.join(sorted(unknown))}")
        values["skills"] = list(dict.fromkeys(values["skills"]))
    if "instructions" in values:
        text = values["instructions"].strip()
        values["instructions"] = text if text and text != agent.instructions else None
    for field, value in values.items():
        setattr(member, field, value)
    member.updated_at = now()
    session.add(member)
    session.add(ChangeLog(brand_id=member.brand_id, area="team", summary=f"Zmieniono: {agent.name}"))
    return member


def reset_member(session: Session, member: TeamMember) -> TeamMember:
    agent = AGENTS_BY_KEY[member.agent_key]
    member.enabled = True
    member.model = "auto"
    member.collaboration = agent.collaboration
    member.skills = list(agent.skills)
    member.instructions = None
    member.updated_at = now()
    session.add(member)
    session.add(ChangeLog(brand_id=member.brand_id, area="team",
                          summary=f"Przywrócono domyślne: {agent.name}"))
    return member
