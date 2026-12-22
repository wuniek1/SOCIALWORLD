"""Zespół marki: dobór składu startowego i zmiany ustawień agentów."""

from sqlmodel import Session, select

from studio.catalog.agents import AGENTS, AGENTS_BY_KEY, COLLABORATIVE, Agent
from studio.models import Brand, ChangeLog, TeamMember, now
from studio.schemas import OwnAgentIn, TeamMemberUpdate
from studio.services import skills
from studio.services.prompts import agent_of

MAX_OWN = 10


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


def own_of(session: Session, brand_id: str) -> list[TeamMember]:
    return [member for member in team_of(session, brand_id) if member.task]


def _check_name(name: str, others: list[TeamMember]) -> None:
    if name.casefold() in {agent.name.casefold() for agent in (*others, *AGENTS)}:
        raise ValueError(f"Agent „{name}” już jest w Załodze. Wybierz inną nazwę.")


def add_own(session: Session, brand_id: str, data: OwnAgentIn) -> TeamMember:
    own = own_of(session, brand_id)
    if len(own) >= MAX_OWN:
        raise ValueError(f"Marka ma już {MAX_OWN} własnych agentów. Usuń jednego, żeby dodać nowego.")
    _check_name(data.name, own)
    member = TeamMember(brand_id=brand_id, agent_key=skills.custom_key(data.name, {m.agent_key for m in own}),
                        origin="user", **data.model_dump())
    session.add(member)
    session.add(ChangeLog(brand_id=brand_id, area="team", summary=f"Własny agent: {member.name}"))
    return member


def edit_own(session: Session, member: TeamMember, data: OwnAgentIn) -> TeamMember:
    if not member.task:
        raise ValueError("Rolę z katalogu zmienisz w jej ustawieniach.")
    _check_name(data.name, [other for other in own_of(session, member.brand_id) if other.id != member.id])
    member.name, member.duty, member.task, member.instructions = data.name, data.duty, data.task, data.instructions
    if member.task != "author":
        member.collaboration = "single"
    member.updated_at = now()
    session.add(member)
    session.add(ChangeLog(brand_id=member.brand_id, area="team", summary=f"Zmieniono: {member.name}"))
    return member


def remove_own(session: Session, member: TeamMember) -> None:
    if not member.task:
        raise ValueError("Usunąć można tylko własnego agenta. Rolę z katalogu wyłączysz przełącznikiem.")
    session.delete(member)
    session.add(ChangeLog(brand_id=member.brand_id, area="team", summary=f"Usunięto własnego agenta: {member.name}"))


def update_member(session: Session, member: TeamMember, change: TeamMemberUpdate) -> TeamMember:
    agent = agent_of(member, member.agent_key)
    if change.enabled is False and agent.core:
        raise ValueError(f"{agent.name} należy do rdzenia zespołu i pracuje zawsze.")
    values = change.model_dump(exclude_none=True)
    if values.get("collaboration", "single") != "single" and member.agent_key not in COLLABORATIVE and member.task != "author":
        raise ValueError(f"{agent.name} pracuje pojedynczo: sposób pracy wybierasz dla autorów szkiców.")
    if "skills" in values:
        unknown = set(values["skills"]) - set(skills.by_key(session, member.brand_id))
        if unknown:
            raise ValueError(f"Nieznane skille: {', '.join(sorted(unknown))}")
        values["skills"] = list(dict.fromkeys(values["skills"]))
    if "instructions" in values:
        text = values["instructions"].strip()
        if member.task and len(text) < 20:
            raise ValueError("Opisz w instrukcji, jak agent ma pracować (co najmniej 20 znaków).")
        values["instructions"] = text if text and text != agent.instructions else None
    for field, value in values.items():
        setattr(member, field, value)
    member.updated_at = now()
    session.add(member)
    session.add(ChangeLog(brand_id=member.brand_id, area="team", summary=f"Zmieniono: {agent.name}"))
    return member


def reset_member(session: Session, member: TeamMember) -> TeamMember:
    if member.task:
        raise ValueError("Własny agent nie ma ustawień domyślnych.")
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
