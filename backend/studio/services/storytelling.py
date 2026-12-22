"""Sposób opowiadania marki: kilka zdań o tym, jak ta jedna marka opowiada, choć żadna inna tak nie robi.

Powstaje raz, przy pierwszym materiale marki, i trafia do Pamięci marki, gdzie właściciel widzi go, wyłącza i usuwa.
Dla agentów to punkt wyjścia: materiał może go rozwinąć, ale nie musi wyglądać jak poprzedni.
"""

from pydantic import Field
from sqlmodel import Session, select

from studio.models import Brand, MemoryEntry
from studio.services import usage
from studio.services.ai import StructuredError, Tolerant, tool_schema
from studio.services.llm import Brain
from studio.services.prompts import system_prompt

KIND = "way"
PROMPT = """Odkryj, jak ta marka opowiada. Nie projektuj jej wyglądu ani tonu od zera: znajdź sposób, który wynika z jej pracy.

Zacznij od prawdy, a nie od reklamy. Zapytaj siebie: co się u niej dzieje, gdy nikt nie patrzy? Co ona mierzy, zapisuje,
słyszy, naprawia, powtarza? Jak mówią do siebie ludzie, którzy to robią, i czym różni się to od języka reklam tej
kategorii? Jakie formy naprawdę istnieją w jej świecie (dokument, rytuał, gra, rozmowa, instrukcja, dźwięk) i co z nich
może stać się formą materiału? Czego cała kategoria używa bez namysłu, a ta marka może sobie odpuścić?

ways: 3–5 zdań po polsku. Każde mówi o czymś innym, na przykład kto lub co może u niej zabierać głos, jaki ma stosunek do
odbiorcy, co traktuje śmiertelnie poważnie, a z czego żartuje, co pokazuje zamiast tłumaczyć, czego nigdy nie zrobi.
Każde zdanie ma otwierać dziesiątki różnych materiałów: to nie jest pomysł na jeden post ani stały szablon.
Test: przeczytaj zdanie, wstawiając inną branżę. Jeśli dalej ma sens, wyrzuć je.
Nie dopisuj faktów o firmie, których nie podano. Gdy wiesz o niej mało, oprzyj się na prawdzie o samej pracy."""


class Ways(Tolerant):
    ways: list[str] = Field(min_length=2, max_length=6)


SCHEMA = tool_schema(Ways)


def ensure(session: Session, brand: Brand, agent_key: str, brain: Brain) -> None:
    """Raz na markę. Gdy właściciel wyłączy wpisy, nie powstają nowe."""
    if session.exec(select(MemoryEntry.id).where(MemoryEntry.brand_id == brand.id, MemoryEntry.kind == KIND)).first():
        return
    try:
        form, completion = brain.structured(system_prompt(session, brand, agent_key), PROMPT, "zapisz_sposob_opowiadania",
                                            "Zapisuje sposób opowiadania marki.", SCHEMA, Ways.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, agent_key, "brand_storytelling", error.completion)
        raise
    usage.record(session, brand.id, agent_key, "brand_storytelling", completion)
    for way in form.ways:
        session.add(MemoryEntry(brand_id=brand.id, kind=KIND, text=way.strip()[:600], source=KIND))
    session.commit()
