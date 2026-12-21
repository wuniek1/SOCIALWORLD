"""Zapis każdego wywołania modelu AI, żeby koszty były widoczne i policzalne."""

from sqlmodel import Session

from studio.models import Usage
from studio.services.ai import Completion


def record(session: Session, brand_id: str, agent_key: str, purpose: str, completion: Completion) -> None:
    session.add(Usage(
        brand_id=brand_id, agent_key=agent_key, provider=completion.provider, model=completion.model, purpose=purpose,
        input_tokens=completion.input_tokens, output_tokens=completion.output_tokens,
        web_searches=completion.web_searches,
    ))
