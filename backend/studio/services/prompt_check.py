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
    motion = ("7. Ruch: czy wiadomo, co się zmienia i co robi kamera, i czy zmieści się to w kilku sekundach?"
              if moving else "")
    return f"""Za chwilę zapłacimy za wygenerowanie tych {paid}. Przeczytaj prompty tak, jakby napisał je ktoś inny, i znajdź
braki.

{direction}

Styl serii (dopisuje go Studio): {style}
Miejsce na tekst: {space}

{listing}

Prompt jest słaby, gdy choć jedna odpowiedź brzmi „nie”:
1. Pomysł: czy ten obraz wykonuje pomysł, czy tylko pokazuje temat? Prosty kadr jest dobry, gdy pomysł jest prosty. Nie
   dokładaj dziwności.
2. Konkret: czy dwóch ilustratorów narysowałoby to samo? Krótki opis jest dobry, jeśli niczego nie zostawia przypadkowi.
3. Znawstwo: czy ktoś z tej branży rozpozna właściwy przedmiot, materiał i sposób pracy, bez błędów rzeczowych?
4. Kadr: czy wiadomo, skąd patrzymy i co jest gdzie, a miejsce na tekst zostaje wolne?
5. Wykonalność: jedna chwila, bez sprzeczności, bez napisów, bez rzeczy, których nie widać?
6. Seria: czy obrazy razem prowadzą pomysł, a to, co powraca, ma wszędzie ten sam opis?
   Naturalność: czy człowiek i miejsce wyglądałyby jak z prawdziwego nagrania, a nie z reklamy, jeśli pomysł nie wymaga reklamy?
{motion}
fixes: tylko słabe prompty, każdy napisany od nowa w całości po angielsku, tak długi, jak wymaga pomysł,
z numerem i gap: czego brakowało, jednym zdaniem po polsku. Dobrych nie ruszaj; gdy wszystkie są dobre, zwróć pustą
listę."""
