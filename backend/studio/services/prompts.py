"""Składanie instrukcji dla agenta: rola, standard pracy, Brand DNA, pamięć marki i włączone skille."""

from sqlmodel import Session, select

from studio.catalog.agents import AGENTS_BY_KEY, OWN_TASKS, Agent
from studio.catalog.process import LANGUAGES, TONES
from studio.catalog.standards import OWN_STANDARDS, STANDARDS
from studio.models import Brand, MemoryEntry, TeamMember
from studio.services import branding, skills

NAMES = {option.key: option.name for option in (*LANGUAGES, *TONES)}


def member_of(session: Session, brand_id: str, agent_key: str) -> TeamMember | None:
    return session.exec(select(TeamMember).where(
        TeamMember.brand_id == brand_id, TeamMember.agent_key == agent_key)).first()


def agent_of(member: TeamMember | None, agent_key: str) -> Agent:
    """Rola z katalogu albo własny agent marki, opisany w całości przez jej właściciela."""
    if agent_key in AGENTS_BY_KEY:
        return AGENTS_BY_KEY[agent_key]
    if member is None:
        return Agent(agent_key, "Usunięty agent", "", "", "", "")
    return Agent(agent_key, member.name, member.name, OWN_TASKS[member.task], member.duty, "")


def system_prompt(session: Session, brand: Brand, agent_key: str) -> str:
    member = member_of(session, brand.id, agent_key)
    agent = agent_of(member, agent_key)
    instructions = (member.instructions if member and member.instructions else agent.instructions)
    if member and member.task:
        instructions = f"{agent.duty}\n{instructions}"
    known = skills.by_key(session, brand.id)
    chosen = [known[key] for key in (member.skills if member else agent.skills) if key in known]
    rules = session.exec(select(MemoryEntry.text).where(
        MemoryEntry.brand_id == brand.id, MemoryEntry.status == "active")).all()

    sections = [
        f"Jesteś agentem „{agent.name}” w zespole marki „{brand.name}”.\n{instructions}",
        OWN_STANDARDS[member.task] if member and member.task else STANDARDS.get(agent_key, ""),
        "\n".join([
            "## Marka",
            f"Czym się zajmuje: {brand.niche}",
            f"Odbiorcy: {brand.audience or 'nie podano'}",
            f"Rynek: {brand.market}. Język publikacji: {NAMES.get(brand.language, brand.language)}.",
            f"Ton: {NAMES.get(brand.tone, brand.tone)}.",
            *branding.describe(brand, branding.kit_of(session, brand.id)),
        ]),
    ]
    if rules:
        sections.append("## Pamięć marki: zasady, których zawsze przestrzegasz\n" + "\n".join(f"- {rule}" for rule in rules))
    if chosen:
        sections.append("## Twoje skille\n" + "\n".join(f"- {skill.name}: {skill.instructions}" for skill in chosen))
    sections.append("Teksty dla odbiorców piszesz w języku publikacji marki, a oceny, uwagi i uzasadnienia po polsku. "
                    "Nie wymyślasz faktów ani liczb: opierasz się na danych, które dostajesz. Gdy standard pracy kłóci się "
                    "z pamięcią marki, instrukcją roli albo uwagą właściciela, ważniejsze są one.")
    return "\n\n".join(section for section in sections if section)
