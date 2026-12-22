"""Zapis każdego wywołania modelu AI, żeby koszty były widoczne i policzalne."""

from sqlmodel import Session

from studio.models import Usage
from studio.services.ai import Completion


def entry(brand_id: str, agent_key: str, purpose: str, completion: Completion) -> Usage:
    return Usage(
        brand_id=brand_id, agent_key=agent_key, provider=completion.provider, model=completion.model, purpose=purpose,
        input_tokens=completion.input_tokens, output_tokens=completion.output_tokens,
        web_searches=completion.web_searches, cache_read_tokens=completion.cache_read,
        cache_write_tokens=completion.cache_write,
    )


def record(session: Session, brand_id: str, agent_key: str, purpose: str, completion: Completion) -> None:
    """Zapis od razu: koszt powstał, nawet jeśli dalsza praca się nie uda. Krótka transakcja nie blokuje też
    bazy, gdy agent w tle czeka na kolejną odpowiedź modelu, a ekran albo inny agent chce coś zapisać."""
    session.add(entry(brand_id, agent_key, purpose, completion))
    session.commit()


def record_units(session: Session, brand_id: str, provider: str, purpose: str, units: int, model: str = "") -> None:
    """Zużycie usług bez tokenów: jednostki limitu YouTube albo liczba wyników Apify."""
    if units:
        session.add(Usage(brand_id=brand_id, agent_key="", provider=provider, model=model, purpose=purpose, units=units))


def record_clients(session: Session, brand_id: str, purpose: str, youtube=None, apify=None) -> None:
    if youtube is not None:
        record_units(session, brand_id, "youtube", purpose, youtube.units)
    if apify is not None:
        for platform, count in apify.results.items():
            record_units(session, brand_id, "apify", purpose, count, model=platform)


def record_usd(session: Session, brand_id: str, provider: str, purpose: str, usd: float, model: str = "") -> None:
    """Zlecenie rozliczane przez dostawcę w dolarach (np. klip Higgsfield)."""
    session.add(Usage(brand_id=brand_id, agent_key="", provider=provider, model=model, purpose=purpose, usd=usd))
    session.commit()
