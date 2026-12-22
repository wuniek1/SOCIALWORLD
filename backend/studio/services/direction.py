"""Kierunek materiału: dla kogo, w jakiej chwili i z jaką emocją powstaje ten jeden projekt.

Powstaje raz na projekt, przed szkicem. Dostają go autor, Strażnik marki, Grafik i Reżyser wideo, więc tekst, obraz,
ruch i muzyka prowadzą odbiorcę do tego samego uczucia, a żaden prompt nie jest szablonem z wklejoną nazwą marki.
"""

from pydantic import Field
from sqlmodel import Session, col, select

from studio.catalog.process import PLATFORM_NAMES
from studio.models import AudienceSegment, Brand, ProductionItem, Topic
from studio.services import people, results, usage
from studio.services.ai import StructuredError, Tolerant, tool_schema
from studio.services.llm import Brain
from studio.services.prompts import system_prompt

RECENT = 5  # tyle ostatnich uwag właściciela i zatwierdzonych haków uczy następny materiał


class Direction(Tolerant):
    person: str = Field(min_length=10, max_length=400)
    moment: str = Field(min_length=10, max_length=400)
    unsaid: str = Field(min_length=5, max_length=300)
    feeling_from: str = Field(min_length=3, max_length=150)
    feeling_to: str = Field(min_length=3, max_length=150)
    voice: str = Field(min_length=5, max_length=400)
    look: str = Field(min_length=20, max_length=500)
    details: list[str] = Field(min_length=3, max_length=8)
    only_us: str = Field(min_length=5, max_length=300)
    trap: str = Field(min_length=5, max_length=300)


SCHEMA = tool_schema(Direction)


def of(session: Session, brand: Brand, item: ProductionItem, agent_key: str, brain: Brain) -> str:
    """Kierunek projektu jako tekst do promptu. Starszy projekt dostaje go przy pierwszej grafice albo rolce."""
    if not item.direction:
        try:
            form, completion = brain.structured(system_prompt(session, brand, agent_key), _prompt(session, item),
                                                "zapisz_kierunek", "Zapisuje kierunek materiału.", SCHEMA,
                                                Direction.model_validate)
        except StructuredError as error:
            usage.record(session, brand.id, agent_key, "production_direction", error.completion)
            raise
        item.direction = form.model_dump()
        session.add(item)
        usage.record(session, brand.id, agent_key, "production_direction", completion)
    return text(item)


def text(item: ProductionItem) -> str:
    if not item.direction:
        return ""
    form = Direction.model_validate(item.direction)
    return f"""Kierunek tego materiału (wspólny dla tekstu, obrazu, ruchu i muzyki):
- Człowiek: {form.person}
- Chwila: {form.moment}
- Czego nie powie na głos: {form.unsaid}
- Uczucie: od „{form.feeling_from}” do „{form.feeling_to}”
- Głos marki tutaj: {form.voice}
- Język obrazu w tym materiale: {form.look}
- Prawdziwe szczegóły tego świata: {"; ".join(form.details)}
- Tylko ta marka może to powiedzieć, bo: {form.only_us}
- Pułapka, czyli wersja, którą zrobiłby każdy: {form.trap}"""


def _prompt(session: Session, item: ProductionItem) -> str:
    segment = session.get(AudienceSegment, item.segment_id) if item.segment_id else None
    topic = session.get(Topic, item.topic_id) if item.topic_id else None
    reader = (people.describe(segment) if segment
              else "wybierz jedną osobę z ludzi marki, w którą ten temat trafia najmocniej")
    platform = PLATFORM_NAMES.get(item.platform, item.platform)
    hook = item.content.get("hook", "")
    return f"""Zanim ktokolwiek napisze zdanie albo narysuje kadr, ustal kierunek jednego materiału na {platform}.
Temat: {item.title}
Brief: {item.brief or 'brak'}
{f"Co się dzieje: {topic.summary} Dlaczego teraz: {topic.why_now}" if topic else ""}
{f"Gotowy hak, do którego kierunek ma pasować: {hook}" if hook else ""}
Dla kogo: {reader}
{_lessons(session, item)}

Podejście wynika z tej marki i tego zadania. Nie zakładaj z góry wzruszenia, problemu ani domowej sceny: marka może budzić
apetyt, dumę, zachwyt, pewność, ciekawość, śmiech albo spokój. Test: zasłoń nazwę marki. Jeśli ten kierunek pasowałby
też komuś z innej branży albo konkurentowi o innym charakterze, zacznij od nowa.

Pisz jak ktoś, kto zna tę osobę i jej świat, a nie jak dział marketingu. Wypełnij po polsku:
- person: jeden człowiek, nie grupa: wiek, czym się zajmuje, co ma teraz w rękach;
- moment: konkretna godzina, miejsce i to, co wydarzyło się minutę wcześniej;
- unsaid: zdanie, które ta osoba myśli, ale go nie powie, jej słowami;
- feeling_from, feeling_to: co czuje, zanim trafi na materiał, i co ma poczuć po nim. Precyzyjnie i z powodem:
  nie „radość”, tylko „duma, że zauważył różnicę, której inni nie widzą”;
- voice: charakter marki w tej rozmowie jako para z granicą, rejestr i rytm zdań oraz jedno zdanie, które mogłaby tu
  powiedzieć;
- look: język obrazu tego materiału, po którym i tak poznasz markę: technika (reportaż, studio, martwa natura, ilustracja, 3D,
  kolaż, coś innego), światło, kolor, energia i tempo ruchu, oraz czego u niej nigdy nie zobaczysz. Styl
  wizualny marki to punkt wyjścia: ten temat może potrzebować innego światła, techniki albo palety;
- details: 4–6 rzeczy z tego świata, które widać, słychać albo czuć pod palcami, nazwane tak dokładnie, jak umie tylko ktoś
  stamtąd: rodzaj, materiał, wymiar, stan (nowe, wypolerowane albo zużyte, zależnie od marki). Bez cudzych marek i nazwisk;
- only_us: co w tej marce daje jej prawo o tym mówić;
- trap: najbardziej oczywista wersja tego materiału, której nie robimy.
To wyobrażona scena, więc nie podawaj jej jako faktu o firmie ani jako historii prawdziwego klienta."""


def _lessons(session: Session, item: ProductionItem) -> str:
    """Czego nauczyły poprzednie projekty: uwagi właściciela, haki, które przyjął bez poprawek, wygląd,
    którego nie powtarzamy, i prawdziwe wyniki."""
    others = session.exec(select(ProductionItem).where(ProductionItem.brand_id == item.brand_id,
                                                       ProductionItem.id != item.id)
                          .order_by(col(ProductionItem.updated_at).desc()).limit(40)).all()
    notes = [note for other in others for note in reversed(other.feedback)][:RECENT]
    liked = [other.content["hook"] for other in others if other.status == "approved" and not other.auto_approved
             and not other.feedback and not other.edited and other.content.get("hook")][:RECENT]
    looks = [other.direction["look"] for other in others if other.direction][:3]
    lines = []
    if notes:
        lines.append("Uwagi właściciela do poprzednich materiałów (weź z nich gust, nie temat): " + " | ".join(notes))
    if looks:
        lines.append("Tak wyglądały ostatnie materiały. Ten ma wyglądać inaczej: " + " | ".join(looks))
    if liked:
        lines.append("Haki, które przyjął bez poprawek: " + " | ".join(liked))
    lines.append(results.facts(session, item.brand_id))
    return "\n".join(filter(None, lines))
