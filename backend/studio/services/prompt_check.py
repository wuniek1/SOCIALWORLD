"""Kontrola promptów przed płatnym generowaniem: agent szuka braków w opisach obrazów i ujęć i przepisuje słabe.

Druga lektura kosztuje kilka centów, a źle opisany obraz albo klip płaci się w całości i trzeba go powtórzyć.
"""

from dataclasses import dataclass, replace

from pydantic import Field
from sqlmodel import Session

from studio.models import Brand
from studio.services import usage
from studio.services.ai import StructuredError, Tolerant, tool_schema
from studio.services.llm import Brain
from studio.services.prompts import system_prompt


@dataclass(frozen=True)
class Shot:
    visual: str
    motion: str = ""


class Fix(Tolerant):
    number: int = Field(ge=1)
    gap: str = Field(default="", max_length=300)
    visual: str = Field(min_length=20, max_length=1200)
    motion: str = Field(default="", max_length=500)


class FixesForm(Tolerant):
    fixes: list[Fix] = Field(default_factory=list, max_length=20)


SCHEMA = tool_schema(FixesForm)


def improve(session: Session, brand: Brand, agent_key: str, brain: Brain, direction: str, style: str,
            shots: list[Shot], texts: list[str], space: str) -> list[Shot]:
    """Te same ujęcia, ze słabymi opisami napisanymi od nowa. Gdy kontrola się nie uda, zostają pierwotne."""
    try:
        form, completion = brain.structured(system_prompt(session, brand, agent_key),
                                            _prompt(direction, style, shots, texts, space), "zapisz_poprawki_promptow",
                                            "Zapisuje nowe wersje słabych promptów.", SCHEMA, FixesForm.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, agent_key, "prompt_check", error.completion)
        return shots
    usage.record(session, brand.id, agent_key, "prompt_check", completion)
    fixes = {fix.number: fix for fix in form.fixes}
    return [replace(shot, visual=fix.visual, motion=fix.motion or shot.motion) if (fix := fixes.get(number)) else shot
            for number, shot in enumerate(shots, 1)]


def _prompt(direction: str, style: str, shots: list[Shot], texts: list[str], space: str) -> str:
    moving = any(shot.motion for shot in shots)
    listing = "\n\n".join(f"{number}. Tekst przy obrazie: {copy or 'brak'}\nvisual: {shot.visual}"
                          + (f"\nmotion: {shot.motion}" if moving else "")
                          for number, (shot, copy) in enumerate(zip(shots, texts, strict=True), 1))
    paid = "obrazów i klipów" if moving else "obrazów"
    motion = ("8. Ruch: jedna czynność z początkiem i końcem, jeden ruch kamery w tempie marki, do zmieszczenia w kilku sekundach?"
              if moving else "")
    length = "visual 50–110 słów, motion 15–40 słów" if moving else "visual 50–110 słów"
    return f"""Za chwilę zapłacimy za wygenerowanie tych {paid}. Przeczytaj prompty tak, jakby napisał je ktoś inny, i znajdź
braki.

{direction}

Styl serii (dopisuje go Studio): {style}
Miejsce na tekst: {space}

{listing}

Prompt jest słaby, gdy choć jedna odpowiedź brzmi „nie”:
1. Konkret: czy główna rzecz ma rodzaj, materiał, stan i tam, gdzie to naturalne, liczbę albo wymiar? Czy dwóch
   ilustratorów narysowałoby to samo?
2. Emocja: czy widać uczucie z kierunku w geście, postawie, przedmiocie albo świetle, bez nazywania go przymiotnikiem?
3. Ta marka: zasłoń nazwę. Czy po technice, świetle, energii i szczegółach poznasz, czyj to obraz? Jeśli ten sam opis
   pasowałby marce z innej branży albo o innym charakterze, prompt jest za ogólny.
4. Pomysł: czy obraz mówi coś, czego nie mówi tekst, i omija pułapkę z kierunku?
5. Kadr: czy podano plan, kąt i położenie motywu, a miejsce na tekst zostaje wolne?
6. Wykonalność: jedna chwila, bez sprzeczności, bez napisów, bez metafor, których nie da się sfotografować?
7. Seria: czy sąsiednie obrazy różnią się planem i motywem, a powracająca osoba ma wszędzie ten sam opis?
{motion}
fixes: tylko słabe prompty, każdy napisany od nowa w całości po angielsku ({length}),
z numerem i gap: czego brakowało, jednym zdaniem po polsku. Dobrych nie ruszaj; gdy wszystkie są dobre, zwróć pustą
listę."""
