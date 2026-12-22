"""Pomysł na materiał: co się w nim dzieje i jaką ma formę. Dopiero z niego powstają tekst, obraz i ruch.

Dwa kroki, raz na projekt. Najpierw agent wymyśla kilka pomysłów, w tym jeden zupełnie prosty. Potem czyta je jak odbiorca
i ocenia po kolei: czy pomysł jest jasny, prawdziwy i przydatny. Dopiero z tych, które przeszły, wybiera ten, który nie
powtarza ostatnich materiałów marki. Prosta, zwyczajna myśl nie jest wadą.
"""

from pydantic import Field, model_validator
from sqlmodel import Session, col, select

from studio.catalog.process import FORMAT_NAMES, PLATFORM_NAMES
from studio.models import AudienceSegment, Brand, ProductionItem, Topic
from studio.services import people, results, samples, storytelling, usage
from studio.services.ai import StructuredError, Tolerant, tool_schema
from studio.services.llm import Brain
from studio.services.prompts import system_prompt

RECENT = 5  # tyle ostatnich uwag właściciela i zatwierdzonych haków uczy następny materiał
NO_REPEAT = 8  # budowy tylu ostatnich materiałów nie powtarzamy

CRAFT = {
    "graphics": "Grafika albo karuzela do 12 slajdów. Slajd to obraz z generatora (fotografia, ilustracja, 3D, wycinanka, "
                "schemat, sama faktura) i tekst, który Studio kładzie na nim fontem marki: nagłówek i kilka zdań. Slajd "
                "może mieć sam tekst albo sam obraz. Na obrazie nie da się wygenerować czytelnych napisów.",
    "video": "Rolka ze scen po kilka sekund: obraz z generatora wprawiony w ruch albo własne nagranie marki. Do tego jeden "
             "lektor, napisy, krótki tekst na ekranie i muzyka. Każdy z tych elementów można pominąć, także lektora: "
             "wtedy niosą ją obraz i muzyka. Postacie nie rozmawiają w kadrze na głos.",
}


class Idea(Tolerant):
    idea: str = Field(min_length=20, max_length=500)
    form: str = Field(min_length=10, max_length=300)
    truth: str = Field(min_length=10, max_length=300)


class Ideas(Tolerant):
    ideas: list[Idea] = Field(min_length=4, max_length=8)


class Verdict(Tolerant):
    number: int
    message: str = Field(default="", max_length=300)
    invented: str = Field(default="", max_length=300)
    gives: str = Field(default="", max_length=300)
    repeats: bool = False

    def passed(self) -> bool:
        """Jasny (da się powiedzieć jednym zdaniem), prawdziwy (nic zmyślonego) i przydatny odbiorcy."""
        return bool(self.message.strip() and self.gives.strip() and not self.invented.strip())


class Direction(Tolerant):
    verdicts: list[Verdict] = Field(min_length=1, max_length=8)
    chosen: int = 0
    idea: str = Field(min_length=20, max_length=900)
    form: str = Field(min_length=10, max_length=700)
    skeleton: str = Field(min_length=10, max_length=300)
    truth: str = Field(min_length=10, max_length=400)
    voice: str = Field(min_length=5, max_length=400)
    look: str = Field(min_length=20, max_length=600)
    details: list[str] = Field(default_factory=list, max_length=10)
    avoid: str = Field(min_length=5, max_length=400)

    @model_validator(mode="after")
    def _survived(self):
        """Odrzuconego pomysłu nie wolno wybrać: model dostaje błąd i poprawia wybór. Powtórka przegrywa tylko
        z pomysłem, który też jest jasny, prawdziwy i przydatny."""
        verdict = next((verdict for verdict in self.verdicts if verdict.number == self.chosen), None)
        if self.chosen and verdict is None:
            raise ValueError("chosen wskazuje pomysł bez oceny w verdicts.")
        if verdict and not verdict.passed():
            raise ValueError("Wybrany pomysł jest niejasny, zmyślony albo nic nie daje. Wybierz inny albo zbuduj nowy i wpisz chosen 0.")
        if verdict and verdict.repeats and any(other.passed() and not other.repeats for other in self.verdicts):
            raise ValueError("Wybrany pomysł powtarza ostatnie materiały, a jest inny, równie dobry. Wybierz tamten.")
        return self


IDEAS_SCHEMA = tool_schema(Ideas)
SCHEMA = tool_schema(Direction)


def of(session: Session, brand: Brand, item: ProductionItem, agent_key: str, brain: Brain) -> str:
    """Pomysł projektu jako tekst do promptu. Starszy projekt dostaje go przy pierwszej grafice albo rolce."""
    if not item.direction:
        storytelling.ensure(session, brand, agent_key, brain)
        system = system_prompt(session, brand, agent_key)
        task = _task(session, item)

        def ask(prompt: str, tool: str, description: str, schema: dict, form: type):
            try:
                answer, completion = brain.structured(system, prompt, tool, description, schema, form.model_validate)
            except StructuredError as error:
                usage.record(session, brand.id, agent_key, "production_direction", error.completion)
                raise
            usage.record(session, brand.id, agent_key, "production_direction", completion)
            return answer

        ideas = ask(_ideas_prompt(task), "zapisz_pomysly", "Zapisuje pomysły na materiał.", IDEAS_SCHEMA, Ideas)
        chosen = ask(_choice_prompt(task, ideas), "zapisz_kierunek", "Zapisuje wybrany pomysł.", SCHEMA, Direction)
        item.direction = chosen.model_dump(exclude={"verdicts", "chosen"})
        session.add(item)
        session.commit()
    return text(item)


def text(item: ProductionItem) -> str:
    if not item.direction:
        return ""
    form = item.direction
    details = f"\n- Z tego świata: {'; '.join(form['details'])}" if form["details"] else ""
    return f"""Pomysł na ten materiał (prowadzi tekst, obraz, ruch i dźwięk):
- Co się dzieje: {form['idea']}
- Forma: {form['form']}
- Prawda, z której wynika: {form['truth']}
- Głos: {form['voice']}
- Obraz i dźwięk: {form['look']}{details}
- Tego nie robimy: {form['avoid']}
Pomysł decyduje o budowie. Gdy kłóci się z nim zwyczaj formatu, standard pracy albo skill (hak, kroki, puenta, wezwanie na
końcu, zmiana planów), ważniejszy jest pomysł. Zasad marki, prawdy i wymogów prawnych nie przebija."""


def _task(session: Session, item: ProductionItem) -> str:
    segment = session.get(AudienceSegment, item.segment_id) if item.segment_id else None
    topic = session.get(Topic, item.topic_id) if item.topic_id else None
    hook = item.content.get("hook", "")
    return "\n".join(filter(None, [
        f"Materiał: {FORMAT_NAMES.get(item.format, item.format)} na {PLATFORM_NAMES.get(item.platform, item.platform)}.",
        f"Temat: {item.title}",
        f"Brief: {item.brief or 'brak'}",
        f"Co się dzieje: {topic.summary} Dlaczego teraz: {topic.why_now}" if topic else "",
        f"Tekst już powstał i zaczyna się tak: „{hook}”. Pomysł ma do niego pasować." if hook else "",
        f"Dla kogo: {people.describe(segment)}" if segment else "",
        f"Co da się zrobić w Studio: {CRAFT['video' if 'video' in item.format else 'graphics']}",
        _lessons(session, item),
        samples.text(session, item.brand_id, item.id),
    ]))


def _ideas_prompt(task: str) -> str:
    return f"""Wymyśl, czym ma być ten materiał. Nie pisz jeszcze tekstu ani promptów: szukasz myśli wartej czyjegoś czasu i formy,
która najlepiej ją pokaże.

{task}

ideas: 4–6 pomysłów. Zacznij od odbiorcy i tematu: co jest tu prawdą, której on nie wie, o której zapomniał albo której nikt
mu nie powiedział wprost? Co mu to da?
- Pierwszy pomysł jest najprostszy: myśl powiedziana albo pokazana wprost, bez zabiegów. Prosty nie znaczy zawsze taki sam:
  to, co jest najprostsze, zależy od tematu, marki i formatu.
- Pozostałe wychodzą z innych prawd i mają inną budowę, a nie inne rekwizyty. Forma może przyjść spoza reklamy: rozmowa,
  spis, porównanie, dokument, sam obraz, jedno ujęcie. Bierz ją tylko wtedy, gdy ułatwia zrozumienie myśli.
- Nie przebieraj zwykłej rzeczy w dziwną formę. Pomysł, który trzeba tłumaczyć, metafora zamiast tematu, gadające przedmioty
  i dowcip, który zasłania treść, to nie oryginalność.
- Gdy temat stoi na wiedzy, zacznij od czegoś, co odbiorca zna, i dokładaj po jednym fakcie. Liczbę i cytat bierz tylko
  z podanego źródła i mów, czyje są. Eksperta, którego marka nie nagrała, nie udawaj.
- Nie wracaj odruchowo do schematu: osoba o konkretnej godzinie, przedmiot w zbliżeniu, haczyk, wyjaśnienie i puenta.
Do każdego: idea (co się dzieje, tak żeby ktoś mógł go sobie opowiedzieć), form (jak to jest zbudowane od początku do końca)
i truth (z czego wiemy, że to prawda: z briefu, danych marki albo z samej pracy w tej dziedzinie). Pomysł musi dać się wykonać
w Studio."""


def _choice_prompt(task: str, ideas: Ideas) -> str:
    listing = "\n".join(f"{number}. {idea.idea}\n   Forma: {idea.form}\n   Prawda: {idea.truth}"
                        for number, idea in enumerate(ideas.ideas, 1))
    return f"""Ktoś przyniósł pomysły na ten materiał. Przeczytaj je najpierw jak odbiorca, który przewija telefon, a potem jak dyrektor
kreatywny. Nie jesteś ich autorem.

{task}

Pomysły:
{listing}

verdicts, po jednym na pomysł, w tej kolejności:
- message: co odbiorca zrozumie po jednym obejrzeniu, jednym zwykłym zdaniem. Puste, jeśli trzeba by mu to tłumaczyć;
- invented: co w pomyśle jest zmyślone albo udawane: fakt o firmie, klient, liczba, przeżycie. Puste, gdy nic;
- gives: co mu to daje: wiedzę, ulgę, śmiech, wzruszenie, decyzję, piękny widok. Puste, gdy nic;
- repeats: true, gdy budowa jest taka jak w ostatnich materiałach tej marki. Prostota to nie powtórka.

chosen: numer najlepszego pomysłu z wypełnionym message i gives oraz pustym invented. Dopiero gdy kilka jest równie jasnych,
prawdziwych i przydatnych, weź ten bardziej własny dla tej marki. Prosty pomysł wygrywa z oryginalnym, który jest mniej jasny.
Gdy żaden nie przeszedł, zbuduj nowy, prostszy, i wpisz 0.

Potem rozwiń wybrany pomysł, po polsku i zwykłymi słowami:
- idea: co się dzieje, z konkretnym początkiem i końcem;
- form: budowa całości: z ilu i jakich części, w jakim rytmie, kto mówi, czego nie ma. Tyle części, ile potrzebuje myśl.
  Jedno ujęcie albo jedno zdanie też jest budową;
- skeleton: ta budowa bez branży, rekwizytów i nazw, jednym zdaniem;
- truth: skąd wiemy, że to prawda, i dlaczego mówi to właśnie ta marka;
- voice: jak brzmi, z jednym zdaniem na próbę, takim, które człowiek naprawdę powiedziałby na głos; gdy nikt nie mówi, napisz,
  co niesie materiał zamiast słów;
- look: jak obraz i dźwięk niosą tę myśl: technika, światło, kolor, skala, tempo. Styl wizualny marki to punkt wyjścia;
- details: rzeczy, które zna tylko ktoś z tego świata, nazwane dokładnie. Tylko te, których pomysł potrzebuje; może nie
  być żadnej;
- avoid: co zepsułoby ten pomysł w wykonaniu.
Wyobrażonych scen nie podawaj jako faktów o firmie ani historii prawdziwych klientów."""


def _lessons(session: Session, item: ProductionItem) -> str:
    """Czego nauczyły poprzednie projekty: uwagi właściciela, haki, które przyjął bez poprawek, budowa i wygląd,
    których nie powtarzamy, i prawdziwe wyniki."""
    others = session.exec(select(ProductionItem).where(ProductionItem.brand_id == item.brand_id,
                                                       ProductionItem.id != item.id)
                          .order_by(col(ProductionItem.updated_at).desc()).limit(40)).all()
    notes = [note for other in others for note in reversed(other.feedback)][:RECENT]
    liked = [other.content["hook"] for other in others if other.status == "approved" and not other.auto_approved
             and not other.feedback and not other.edited and other.content.get("hook")][:RECENT]
    done = [other.direction for other in others if other.direction][:NO_REPEAT]
    lines = []
    if notes:
        lines.append("Uwagi właściciela do poprzednich materiałów (weź z nich gust, nie temat): " + " | ".join(notes))
    if done:
        lines.append("Budowa ostatnich materiałów. Nie powtarzaj jej, chyba że brief prosi o kolejny odcinek serii: "
                     + " | ".join(form["skeleton"] for form in done))
        lines.append("Tak wyglądały trzy ostatnie. Ten ma wyglądać inaczej: " + " | ".join(form["look"] for form in done[:3]))
    if liked:
        lines.append("Pierwsze zdania, które przyjął bez poprawek: " + " | ".join(liked))
    lines.append(results.facts(session, item.brand_id))
    return "\n".join(filter(None, lines))
