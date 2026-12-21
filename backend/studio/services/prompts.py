"""Składanie instrukcji dla agenta: Brand DNA, pamięć marki, rola i włączone skille."""

from sqlmodel import Session, select

from studio.catalog.agents import AGENTS_BY_KEY
from studio.catalog.process import LANGUAGES, TONES
from studio.catalog.skills import SKILLS_BY_KEY
from studio.models import Brand, MemoryEntry, TeamMember
from studio.services import branding

NAMES = {option.key: option.name for option in (*LANGUAGES, *TONES)}


def member_of(session: Session, brand_id: str, agent_key: str) -> TeamMember | None:
    return session.exec(select(TeamMember).where(
        TeamMember.brand_id == brand_id, TeamMember.agent_key == agent_key)).first()


def system_prompt(session: Session, brand: Brand, agent_key: str) -> str:
    agent = AGENTS_BY_KEY[agent_key]
    member = member_of(session, brand.id, agent_key)
    instructions = (member.instructions if member and member.instructions else agent.instructions)
    skills = [SKILLS_BY_KEY[key] for key in (member.skills if member else agent.skills) if key in SKILLS_BY_KEY]
    rules = session.exec(select(MemoryEntry.text).where(
        MemoryEntry.brand_id == brand.id, MemoryEntry.status == "active")).all()

    sections = [
        f"Jesteś agentem „{agent.name}” w zespole marki „{brand.name}”.\n{instructions}",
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
    if skills:
        sections.append("## Twoje skille\n" + "\n".join(f"- {skill.name}: {skill.instructions}" for skill in skills))
    sections.append("Piszesz po polsku. Nie wymyślasz faktów ani liczb: opierasz się na danych, które dostajesz.")
    return "\n\n".join(sections)
