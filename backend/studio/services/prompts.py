"""Składanie instrukcji dla agenta: rola, standard pracy, Brand DNA, ludzie marki, pamięć marki i włączone skille."""

from sqlmodel import Session, col, select

from studio.catalog.agents import ADVISORS, AGENTS_BY_KEY, OWN_TASKS, Agent
from studio.catalog.process import LANGUAGES, TONES
from studio.catalog.standards import OWN_STANDARDS, STANDARDS
from studio.models import Brand, MemoryEntry, TeamMember
from studio.services import branding, people, samples, skills

SOLID_EVIDENCE = 3  # od tylu publikacji wniosek z wyników przestaje być przypuszczeniem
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


def _advice(session: Session, brand_id: str, agent_key: str, task: str, known: dict[str, skills.BrandSkillView]) -> list[str]:
    """Co dopisano w tej marce rolom, które doradzają przy zadaniu. Role bez własnych wskazówek nic nie wnoszą."""
    lines = []
    for key in ADVISORS.get("copywriter" if task == "author" else agent_key, ()):
        member = member_of(session, brand_id, key)
        if member is None or not member.enabled:
            continue
        agent = AGENTS_BY_KEY[key]
        note = (member.instructions or "").removeprefix(agent.instructions).strip()
        own = [f"{known[skill].name}: {known[skill].instructions}" for skill in member.skills
               if skill in known and (known[skill].custom or known[skill].changed)]
        lines += [f"- {agent.name}: {text}" for text in (note, *own) if text]
    return list(dict.fromkeys(lines))


def _is_hint(entry: MemoryEntry) -> bool:
    """Zalecenia głosu, sposób opowiadania i wnioski z wyników inspirują; zakazy i zasady wpisane przez właściciela obowiązują."""
    return entry.kind in {"insight", "way"} or (entry.source == "brand_dna" and entry.text.startswith("Tak: "))


def _hint(entry: MemoryEntry) -> str:
    if entry.evidence is None or entry.evidence >= SOLID_EVIDENCE:
        return entry.text
    return f"{entry.text} (do sprawdzenia: za mało publikacji, żeby uznać to za regułę)"


def system_prompt(session: Session, brand: Brand, agent_key: str) -> str:
    member = member_of(session, brand.id, agent_key)
    agent = agent_of(member, agent_key)
    instructions = (member.instructions if member and member.instructions else agent.instructions)
    if member and member.task:
        instructions = f"{agent.duty}\n{instructions}"
    known = skills.by_key(session, brand.id)
    chosen = [known[key] for key in (member.skills if member else agent.skills) if key in known]
    memory = session.exec(select(MemoryEntry).where(
        MemoryEntry.brand_id == brand.id, MemoryEntry.status == "active",
        col(MemoryEntry.kind).not_in(samples.KINDS))).all()  # wzorce tekstów dostaje tylko ten, kto pisze i ocenia teksty
    hints = [_hint(entry) for entry in memory if _is_hint(entry)]
    rules = [entry.text for entry in memory if not _is_hint(entry)]

    sections = [
        f"Jesteś agentem „{agent.name}” w zespole marki „{brand.name}”.\n{instructions}",
        OWN_STANDARDS[member.task] if member and member.task else STANDARDS.get(agent_key, ""),
        "\n".join([
            "## Marka: materiał, który pomaga ją zrozumieć",
            f"Czym się zajmuje: {brand.niche}",
            f"Odbiorcy: {brand.audience or 'nie podano'}",
            f"Rynek: {brand.market}. Język publikacji: {NAMES.get(brand.language, brand.language)}.",
            f"Ton: {NAMES.get(brand.tone, brand.tone)}.",
            *branding.describe(brand, branding.kit_of(session, brand.id)),
        ]),
    ]
    if known_people := people.main_of(session, brand.id):
        sections.append("## Ludzie, do których mówi marka (najważniejsi pierwsi)\n"
                        + "\n\n".join(map(people.describe, known_people)))
    if hints:
        sections.append("## Jak marka zwykle mówi i co się u niej sprawdza (punkt wyjścia)\n"
                        + "\n".join(f"- {hint}" for hint in hints))
    if rules:
        sections.append("## Pamięć marki: zasady i zakazy, których zawsze przestrzegasz\n" + "\n".join(f"- {rule}" for rule in rules))
    if chosen:
        sections.append("## Twoje skille\n" + "\n".join(f"- {skill.name}: {skill.instructions}" for skill in chosen))
    if advice := _advice(session, brand.id, agent_key, member.task if member else "", known):
        sections.append("## Wskazówki reszty Załogi do tego zadania\n" + "\n".join(advice))
    sections.append("Teksty dla odbiorców piszesz w języku publikacji marki, a oceny, uwagi i uzasadnienia po polsku. "
                    "Opis marki ma Ci pomóc ją zrozumieć. Nie przepisuj z niego słów i nie upychaj w każdym materiale jej "
                    "kolorów, haseł i stałych rekwizytów. Gdy temat tego wymaga, odejdź od zwykłego tonu i wyglądu, byle "
                    "materiał dalej był w jej charakterze. Zawsze obowiązują tylko prawda, zakazy i zasady z pamięci marki "
                    "oraz jej poprawna nazwa i logo. "
                    "Nie wymyślasz faktów ani liczb: opierasz się na danych, które dostajesz. Gdy standard pracy kłóci się "
                    "z pamięcią marki, instrukcją roli albo uwagą właściciela, ważniejsze są one.")
    return "\n\n".join(section for section in sections if section)
