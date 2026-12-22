"""Kreator logo: propozycje znaku, poprawki i zapis trzech wersji w Brandingu.

Grafik zaczyna od jednej prawdy o marce i projektuje różne rodzaje logo. Część rysuje od razu jako SVG, a część opisuje modelowi
graficznemu OpenAI i Studio zamienia obraz na wektor. Potem juror ocenia gotowe logo i na ekran trafiają tylko najlepsze.
Nazwę obok znaku składa Studio z fontu; w logotypie jej litery są przerobione, więc pisownię sprawdza juror.
Kreator działa na marce (Branding) i na szkicu marki (First Wave), dlatego projekt logo ma jednego z dwóch właścicieli.
"""

import io
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, TypeVar

import httpx
from PIL import Image, ImageOps
from pydantic import Field
from sqlmodel import Session, select

from studio.catalog.first_wave import NAME as FIRST_WAVE
from studio.catalog.fonts import FONTS, font_file
from studio.catalog.logo import (
    DRAWN,
    IMAGE_QUALITY,
    KEEP_SCORE,
    KINDS,
    MAX_MARKS,
    MAX_SHOWN,
    MIN_SHOWN,
    PAINTED,
    REFINE_USD,
    ROUND_USD,
    SOURCES,
)
from studio.models import Brand, BrandDraft, LogoProject, Usage, new_id, now
from studio.services import branding, costs, diagnostics, llm, logo_art, notifications, usage
from studio.services.ai import AIError, StructuredError, Tolerant, tool_schema
from studio.services.colors import INK, WHITE
from studio.services.credentials import connected_secret
from studio.services.jobs import STOPPED, JobContext, JobError, is_stale, launch
from studio.services.logo_art import Design, LogoArtError
from studio.services.openai import OpenAIClient
from studio.services.recraft import MODEL as RECRAFT_MODEL
from studio.services.recraft import RecraftClient

T = TypeVar("T")
AGENT = "graphic_designer"
WIDE = (1536, 1024)  # obraz całego logotypu
CRAFT = """Jesteś dyrektorem artystycznym studia identyfikacji wizualnej. Projektujesz logo, które marka może nosić dwadzieścia lat.

Jak pracujesz:
- Zaczynasz od jednej prawdy o marce: co obiecuje tym ludziom i czego konkurent nie mógłby o sobie powiedzieć. Szukasz na nią
  najkrótszej formy: zmiany, napięcia albo gestu w kształcie. Nie ilustrujesz opisu marki.
- Rozważasz co najmniej dziesięć pomysłów i zostawiasz najlepsze. Test zamiany: jeśli pod logo można podpisać inną firmę i nadal
  pasuje, pomysł odpada.
- Logo to nie obrazek obok nazwy. Znak i litery mają wspólną grubość, promienie, kąty i detal; jedno wynika z drugiego.
- Kształt jest zbudowany: siatka, powtarzające się promienie, równe odstępy, świadome światło, wyraźna sylwetka w 16 px.
- Dojrzałość to powściągliwość i precyzja: jeden zaskakujący ruch, reszta spokojna.

Odrzucasz od razu:
- scenki i zestawy przedmiotów (kubek na ławce, krzesło z kurtką, budynek z drzwiami), w ogóle więcej niż jeden przedmiot,
- ogólniki, które pasują każdemu: koła i półkola, słupki, łuki, kropka w literze, fale, listek, słońce, strzałka,
- pierwsze skojarzenie z branżą, piktogram z biblioteki ikon, dziecięcą naiwność, ozdobniki bez powodu,
- podobieństwo do znaków istniejących firm."""
KIND_RULES = {
    "wordmark": "logotyp: cała nazwa, w której jedna litera albo styk dwóch liter niesie pomysł; reszta liter zostaje spokojna",
    "monogram": "monogram: inicjały albo pierwsza litera zbudowane od nowa tak, że forma litery sama mówi o marce",
    "emblem": "emblemat: zwarta, zamknięta forma z jednym motywem w środku, jak stempel albo naszywka, bez napisów",
    "symbol": "symbol: jeden kształt bez liter, w którym spotykają się dwa znaczenia ważne dla marki",
}
JURY = """Jesteś surowym jurorem konkursu na znaki firmowe. Oglądasz gotowe rysunki, a nie zamiary autora, i oceniasz to, co widać.
Przeciętne, poprawne logo dostaje u Ciebie 55, a takie, które bez wstydu pokazałbyś klientowi, co najmniej 75. Ponad 90 zdarza
się rzadko."""
SVG_RULES = """Zasady SVG: viewBox="0 0 1000 1000", znak wypełnia ok. 80% pola i jest optycznie wyśrodkowany. Tylko path, circle,
ellipse, rect, polygon i g. Płaskie wypełnienia: {primary} (główny), {accent} (akcent, oszczędnie albo wcale) i #FFFFFF na
wycięcia. Bez tła, gradientów, cieni, tekstu, stylów i masek. Krzywe C i A z małą liczbą punktów, równe łuki, symetria
policzona ze współrzędnych, żadna część nie cieńsza niż 40 jednostek. Zanim zapiszesz ścieżkę, ustal siatkę i osie."""
PAINT_RULES = """Flat vector artwork by a top identity studio, centered on a pure white (#FFFFFF) background with a generous
margin. Exactly two solid flat colors: {primary} (main) and {accent} (one small accent), plus white cutouts. Mature, restrained
and precise: consistent radii, even spacing, deliberate negative space, perfectly crisp edges, uniform fills. No scene, no
collection of objects, no extra text, no gradients, no shading, no shadows, no texture, no mockup, no frame around the artwork,
a single version only. Original design that does not resemble any existing company logo."""
MARK_TASK = "A professional logo mark: one compact, memorable symbol whose silhouette reads at 16 pixels. No letters.\n"
WORDMARK_TASK = """Redesign the attached wordmark into a finished custom logotype. It must read exactly "{name}", with every letter
present, correctly spelled and easy to read, on one line. Keep the style and weight of the attached letters and change only
what the idea needs:\n"""
AVATAR_TASK = """The attached image is a finished logotype. Draw only its reworked letter as a square app icon mark: the same shape,
weight and colors, large and centered, with nothing else around it. It is a logo mark for very small sizes.\n"""
EDIT_TASK = "Edit the attached logo. Keep its idea, composition and proportions, and change only what is requested.\n"


class DrawnMark(Tolerant):
    kind: Literal["wordmark", "monogram", "emblem", "symbol"]
    title: str = Field(min_length=2, max_length=60)
    idea: str = Field(default="", max_length=240)
    svg: str = Field(min_length=20)
    font: str = ""
    upper: bool = False
    tracking: int = Field(default=0, ge=-60, le=300)
    hidden: list[int] = Field(default_factory=list)
    letters: str = ""


class PaintedMark(Tolerant):
    kind: Literal["wordmark", "monogram", "emblem", "symbol"]
    title: str = Field(min_length=2, max_length=60)
    idea: str = Field(default="", max_length=240)
    prompt: str = Field(min_length=20, max_length=1500)


class MarksForm(Tolerant):
    promise: str = Field(min_length=10, max_length=300)
    rejected: list[str] = Field(default_factory=list)
    drawn: list[DrawnMark]
    painted: list[PaintedMark] = Field(default_factory=list)


class Verdict(Tolerant):
    number: int
    brand: int = Field(ge=0, le=100)
    original: int = Field(ge=0, le=100)
    mature: int = Field(ge=0, le=100)
    craft: int = Field(ge=0, le=100)
    small: int = Field(ge=0, le=100)
    unusable: bool = False
    svg: str = ""

    @property
    def score(self) -> float:
        """Najsłabsza cecha waży tyle co wszystkie razem: ładny ogólnik nadal jest ogólnikiem."""
        marks = (self.brand, self.original, self.mature, self.craft, self.small)
        return (sum(marks) / len(marks) + min(marks)) / 2


class JuryForm(Tolerant):
    verdicts: list[Verdict]


class RefinedForm(Tolerant):
    svg: str = Field(min_length=20)
    letters: str = ""


@dataclass(frozen=True)
class Subject:
    """To, co logo musi wiedzieć o marce, także zanim marka powstanie."""

    name: str
    about: str
    colors: dict[str, str]
    font: Path


# --- projekt logo --------------------------------------------------------------------------------------------


def project_of(session: Session, owner: Brand | BrandDraft) -> LogoProject:
    field = LogoProject.brand_id if isinstance(owner, Brand) else LogoProject.draft_id
    project = session.exec(select(LogoProject).where(field == owner.id)).first()
    if project is None:
        return LogoProject(**{field.key: owner.id})
    if project.status == "working" and is_stale(project.updated_at):
        project.status, project.error = "ready", STOPPED
        _save(session, project)
    return project


def subject_of(session: Session, data_dir: Path, owner: Brand | BrandDraft) -> Subject:
    if isinstance(owner, Brand):
        kit = branding.kit_of(session, owner.id)
        font = branding.font_path(data_dir, kit, "heading")
        brand, tagline, style = owner.model_dump(), "", kit.style_note
    else:
        brand, tagline, style = (owner.choice.get(key) or "" for key in ("brand", "tagline", "style_note"))
        font = font_file(owner.choice.get("heading_font", ""), "heading")
        if not brand or not brand.get("name", "").strip():
            raise JobError("Najpierw wybierz nazwę marki.")
    about = (f"Nazwa: {brand['name']}\nCo robi: {brand.get('niche', '')}\nOdbiorcy: {brand.get('audience', '')}\n"
             f"Głos marki: {brand.get('voice_do', '') or 'brak'}\nHasło: {tagline or 'brak'}\nStyl obrazów: {style or 'brak'}")
    return Subject(brand["name"], about, brand.get("colors") or {}, font or font_file(FONTS[0], "heading"))


def view(session: Session, box, project: LogoProject) -> dict:
    painter, vectors = (connected_secret(session, box, provider) is not None for provider in ("openai", "recraft"))
    return {"status": project.status, "error": project.error, "painter": painter,
            "marks": [{"id": mark["id"], "title": mark["title"], "idea": mark["idea"], "whole": _design(mark).whole,
                       "source": f"{KINDS[mark.get('kind', 'symbol')]} · {SOURCES[mark['source']]}"} for mark in project.marks],
            "layouts": [{"key": key, "name": name} for key, name in logo_art.LAYOUTS.items()],
            "round_usd": ROUND_USD[painter, vectors], "refine_usd": REFINE_USD}


def _design(mark: dict) -> Design:
    return Design(mark["svg"], mark.get("name", ""), mark.get("capital", 0))


def design_of(project: LogoProject, mark_id: str, name: str) -> Design:
    """Wybrane logo; pusty identyfikator to sama nazwa. Litery narysowane dla innej nazwy zastępuje font marki."""
    if not mark_id:
        return Design()
    mark = next((mark for mark in project.marks if mark["id"] == mark_id), None)
    if mark is None:
        raise JobError("Nie ma już tego znaku.")
    return _design(mark) if mark.get("text", name) == name else Design(mark["svg"])


def _save(session: Session, project: LogoProject) -> None:
    project.updated_at = now()
    session.add(project)
    session.commit()
    session.refresh(project)


def _add(session: Session, project: LogoProject, *marks: dict) -> None:
    """Nowe znaki na początku listy, od razu widoczne na ekranie."""
    project.marks = [*({"id": new_id(), **mark} for mark in marks), *project.marks][:MAX_MARKS]
    _save(session, project)


def begin(context: JobContext, session: Session, owner: Brand | BrandDraft, mark_id: str = "", note: str = "") -> LogoProject:
    """Zleca nową rundę znaków albo, z mark_id, poprawkę jednego z nich."""
    problem = llm.missing(session, context.box, owner.id, [AGENT])
    if problem:
        raise JobError(problem)
    project = project_of(session, owner)
    if project.status == "working":
        raise JobError("Grafik już pracuje nad logo. Poczekaj na wynik.")
    subject = subject_of(session, context.data_dir, owner)
    design_of(project, mark_id, subject.name)
    if project.brand_id:
        costs.ensure_budget(session, project.brand_id)
    project.status, project.error = "working", ""
    _save(session, project)
    launch(context, execute, project.id, mark_id, note)
    session.refresh(project)
    return project


def execute(context: JobContext, project_id: str, mark_id: str, note: str) -> None:
    with Session(context.engine) as session, context.http() as http:
        project = session.get(LogoProject, project_id)
        try:
            owner = session.get(Brand, project.brand_id) if project.brand_id else session.get(BrandDraft, project.draft_id)
            subject = subject_of(session, context.data_dir, owner)
            studio = Studio(context, session, http, project, subject, owner.id)
            project.error = studio.refine(mark_id, note) if mark_id else studio.propose()
        except (AIError, LogoArtError, JobError) as error:
            if getattr(error, "diagnostics", ""):
                diagnostics.save(context.log_dir, "logo", error.diagnostics)
            project.error = str(error)
        except Exception as error:  # noqa: BLE001  projekt nie może zostać na zawsze „w toku”
            diagnostics.save(context.log_dir, "logo", repr(error))
            project.error = "Coś poszło nie tak. Spróbuj ponownie."
        project.status = "ready"
        if project.brand_id:
            notifications.notify(session, project.brand_id, "brand", "Znaki logo są gotowe" if not project.error
                                 else "Logo wymaga uwagi", project.error, f"/marka/{project.brand_id}/branding?sekcja=logo",
                                 "error" if project.error else "ok")
        _save(session, project)


# --- praca nad znakami ---------------------------------------------------------------------------------------


def _framed(picture: Image.Image, size: tuple[int, int], ground: str = WHITE) -> Image.Image:
    """Rysunek na środku tła, z marginesem."""
    canvas = Image.new("RGB", size, ground)
    fitted = ImageOps.contain(picture, (round(size[0] * 0.8), round(size[1] * 0.8)))
    canvas.paste(fitted, ((size[0] - fitted.width) // 2, (size[1] - fitted.height) // 2), fitted)
    return canvas


def _jpeg(picture: Image.Image) -> bytes:
    buffer = io.BytesIO()
    picture.save(buffer, "JPEG", quality=90)
    return buffer.getvalue()


@dataclass
class Studio:
    """Jedno zlecenie: propozycje albo poprawka. Zwraca uwagę dla użytkownika, pustą gdy wszystko wyszło."""

    context: JobContext
    session: Session
    http: httpx.Client
    project: LogoProject
    subject: Subject
    owner_id: str

    def __post_init__(self) -> None:
        colors = self.subject.colors
        primary = colors.get("primary") or INK
        self.palette = {"primary": primary, "accent": colors.get("accent") or primary}
        self.paint = logo_art.paints(colors)["main"]
        self.brand_id = self.project.brand_id or ""  # szkic nie ma jeszcze marki
        self.bills: list[Usage] = []  # zlecenia graficzne czekające na zapis kosztu
        self.brain, _ = llm.brain_for(self.session, self.context.box, self.http, self.owner_id, AGENT, art=True)
        self.source = llm.provider_for(self.session, self.context.box, self.owner_id, AGENT)
        openai, recraft = (connected_secret(self.session, self.context.box, provider) for provider in ("openai", "recraft"))
        self.painter = OpenAIClient(openai, self.http) if openai else None
        self.vectors = RecraftClient(recraft, self.http) if recraft else None
        self.painted = [kind for kind in PAINTED if openai or (recraft and kind != "wordmark")]

    def propose(self) -> str:
        subject = self.subject
        known = ", ".join(mark["title"] for mark in self.project.marks)
        weight = round(1000 * logo_art.stem(subject.font) / 1.9)  # znak obok nazwy ma wysokość 1,9 wersalika
        painted = ("painted: po jednym logo z każdego rodzaju, inne pomysły niż w drawn. Namaluje je model graficzny:\n"
                   + "\n".join(f"- {kind}: {KIND_RULES[kind]}" for kind in self.painted) + """
prompt: po angielsku, 3–6 zdań dla ilustratora, który nie zna marki: co dokładnie przedstawia sylwetka, z jakich brył i łuków
się składa, gdzie spotykają się oba znaczenia, co rysuje światło w środku, gdzie leży akcent i jaka jest grubość form (jak
litery nazwy). W wordmark: która litera się zmienia i jak. Bez kolorów i ogólnych pochwał.""") if self.painted else (
            "painted: zostaw pustą listę.")

        def parse(data: dict) -> tuple[list[dict], list[PaintedMark]]:
            form = MarksForm.model_validate(data)
            drawn, problem = [], ""
            for item in form.drawn[:len(DRAWN)]:
                try:
                    drawn.append(self._drawn(item))
                except LogoArtError as error:
                    problem = f"drawn, „{item.title}”: {error}"
            if len(drawn) < 2:
                raise ValueError(problem or f"drawn: podaj {len(DRAWN)} logo")
            return drawn, [item for item in form.painted if item.kind in self.painted][:len(PAINTED)]

        name, _ = logo_art.lettering(subject.name, subject.font)
        drawn, ideas = self._form("logo_marks", f"""Zaprojektuj logo marki. Obraz pokazuje nazwę złożoną fontem marki.

{subject.about}

promise: jedno zdanie, co ta marka obiecuje i czego konkurent nie mógłby o sobie powiedzieć. Każdy pomysł ma z niego wynikać.
rejected: pierwsze skojarzenia, które odrzucasz jako sztampowe, żeby do nich nie wrócić.

drawn: po jednym logo z każdego rodzaju, narysowane przez Ciebie:
{chr(10).join(f"- {kind}: {KIND_RULES[kind]}" for kind in DRAWN)}
title: 2–3 słowa. idea: jedno zdanie po polsku: co widać i co to mówi o tej marce.
svg: znak, a w wordmark sama przerobiona litera jako awatar. Pionowa kreska liter nazwy ma w skali znaku ok. {weight} jednostek:
trzymaj się tej grubości albo jej wielokrotności, a zakończenia i łuki dopasuj do kroju.
{SVG_RULES.format(**self.palette)}
font, upper, tracking: litery nazwy obok znaku (nie dotyczy wordmark). Pusty font to font marki; inny tylko wtedy, gdy znak
tego wymaga: {', '.join(FONTS)}. upper: wersaliki; tracking: odstęp w tysięcznych stopnia pisma.
hidden, letters: tylko wordmark. letters to SVG z nowymi kształtami w układzie współrzędnych liter poniżej (viewBox ma objąć te
pola, y rośnie w dół, linia pisma to y=0), a hidden to numery liter, które te kształty zastępują. Nazwa ma zostać czytelna.
{logo_art.letter_sheet(subject.name, subject.font)}

{painted}

Pomysły, które już padły (podaj inne): {known or 'brak'}""", ("zapisz_znaki", "Zapisuje propozycje logo."), MarksForm, parse,
                                  [_jpeg(_framed(logo_art.picture(name, self.paint, 1000), (1200, 400)))])
        marks, failed = self._illustrated(ideas)
        shown, note = self._judged(drawn + marks)
        _add(self.session, self.project, *shown)
        if failed:
            return f"Nie powstały {len(failed)} z {len(ideas)} logo z modelu graficznego. {failed[0]}"
        return note

    def _drawn(self, item: DrawnMark) -> dict:
        subject = self.subject
        mark = {"kind": item.kind, "title": item.title, "idea": item.idea, "source": self.source, "text": subject.name,
                "svg": logo_art.clean(item.svg, self.palette)}
        if item.kind == "wordmark":
            if not item.letters:
                raise LogoArtError("wordmark wymaga letters z przerobioną literą.")
            added = logo_art.clean(item.letters, self.palette)
            return {**mark, "name": logo_art.reworked(subject.name, subject.font, item.hidden, added)}
        if item.font not in FONTS and not item.upper and not item.tracking:
            return mark
        letters, capital = logo_art.lettering(subject.name.upper() if item.upper else subject.name,
                                              font_file(item.font, "heading") or subject.font, item.tracking)
        return {**mark, "name": letters.svg(), "capital": capital}

    def _illustrated(self, ideas: list[PaintedMark]) -> tuple[list[dict], list[str]]:
        """Logo z modelu graficznego, zamawiane równolegle; druga lista to powody, dla których któreś nie powstało."""
        marks, failed = [], []
        with ThreadPoolExecutor(len(PAINTED)) as pool:
            orders = [pool.submit(self._ordered, idea) for idea in ideas]
        self._pay()
        for idea, order in zip(ideas, orders, strict=True):
            try:
                marks.append({"kind": idea.kind, "title": idea.title, "idea": idea.idea,
                              "source": "recraft" if self._drawn_by_recraft(idea) else "image",
                              "text": self.subject.name, **self._traced(order.result())})
            except (AIError, LogoArtError) as error:
                if getattr(error, "diagnostics", ""):
                    diagnostics.save(self.context.log_dir, "logo", error.diagnostics)
                failed.append(str(error))
        return marks, failed

    def _drawn_by_recraft(self, idea: PaintedMark) -> bool:
        return self.vectors is not None and idea.kind != "wordmark"

    def _ordered(self, idea: PaintedMark) -> dict[str, bytes | str]:
        """Zlecenia u dostawców: działają w osobnym wątku, więc nie dotykają bazy, a rachunki czekają na _pay."""
        if self._drawn_by_recraft(idea):
            svg, usd = self.vectors.vector(f"{MARK_TASK}{idea.prompt}\n\n{PAINT_RULES.format(**self.palette)}",
                                           [self.palette["primary"], self.palette["accent"]])
            self.bills.append(Usage(brand_id=self.brand_id, agent_key=AGENT, provider="recraft", model=RECRAFT_MODEL,
                                    purpose="logo_image", usd=usd))
            return {"svg": svg}
        if idea.kind != "wordmark":
            return {"svg": self._painted(MARK_TASK + idea.prompt)}
        name, _ = logo_art.lettering(self.subject.name, self.subject.font)
        plain = _framed(logo_art.picture(name, self.paint, 1200), WIDE)
        return self._logotype(WORDMARK_TASK.format(name=self.subject.name) + idea.prompt, plain)

    def _logotype(self, task: str, picture: Image.Image) -> dict[str, bytes]:
        """Cały logotyp, a po nim jego litera na awatar."""
        name = self._painted(task, picture, WIDE)
        with Image.open(io.BytesIO(name)) as drawn:
            return {"name": name, "svg": self._painted(AVATAR_TASK, drawn.convert("RGB"))}

    def _painted(self, task: str, reference: Image.Image | None = None, size: tuple[int, int] = (1024, 1024)) -> bytes:
        image, completion = self.painter.image(f"{task}\n\n{PAINT_RULES.format(**self.palette)}", f"{size[0]}x{size[1]}",
                                               IMAGE_QUALITY, [_jpeg(reference)] if reference else None, hint="")
        self.bills.append(usage.entry(self.brand_id, AGENT, "logo_image", completion))
        return image

    def _pay(self) -> None:
        while self.bills:
            self._charge(self.bills.pop())

    def _traced(self, images: dict[str, bytes | str]) -> dict[str, str]:
        return {part: (logo_art.clean if isinstance(image, str) else logo_art.trace)(image, self.palette)
                for part, image in images.items()}

    def _judged(self, marks: list[dict]) -> tuple[list[dict], str]:
        """Juror ogląda gotowe logo, poprawia te z usterką wykonania i przepuszcza tylko mocne, od najlepszego."""
        fixable = [mark["source"] == self.source and mark["kind"] != "wordmark" for mark in marks]

        def parse(data: dict) -> list[tuple[Verdict, dict]]:
            verdicts = {item.number: item for item in JuryForm.model_validate(data).verdicts}
            missing = [str(number) for number in range(1, len(marks) + 1) if number not in verdicts]
            if missing:
                raise ValueError(f"verdicts: brakuje oceny logo {', '.join(missing)}")
            return [(verdict := verdicts[number], {**mark, "svg": logo_art.clean(verdict.svg, self.palette)}
                     if verdict.svg and fixable[number - 1] else mark) for number, mark in enumerate(marks, 1)]

        listing = "\n\n".join(
            f"{number}. {KINDS[mark['kind']]} „{mark['title']}”: {mark['idea']}"
            + (f"\n{logo_art.painted(mark['svg'], self.palette)}" if can_fix else "")
            for number, (mark, can_fix) in enumerate(zip(marks, fixable, strict=True), 1))
        try:
            scored = self._form("logo_marks", f"""Oceń logo marki „{self.subject.name}”.

{self.subject.about}

Każdy obraz to jedno logo, w kolejności listy: całe, na ciemnym tle oraz jako awatar duży i w rozmiarze 48 px.

{listing}

verdicts: ocena każdego logo, każda cecha 0–100:
- brand: czy bez podpisu mówi coś o tej marce; ogólnik, który pasowałby innej firmie, to najwyżej 40;
- original: czy ma pomysł, którego branża nie zna; sztampa i piktogram z biblioteki ikon to najwyżej 40;
- mature: czy wygląda na pracę doświadczonego projektanta; scenka, kilka przedmiotów albo naiwna ilustracja to najwyżej 30;
- craft: równe łuki, wyważenie, brak przypadkowych kształtów, znak i litery z jednej ręki (waga, promienie, proporcja);
- small: czy awatar 48 px jest czytelny i rozpoznawalny.
unusable: true, gdy nazwa ma błąd, brakuje litery, trudno ją przeczytać albo rysunek jest uszkodzony.
svg: kompletny poprawiony znak, tylko gdy ma SVG na liście, pomysł jest mocny, a zawodzi wykonanie; wtedy oceny dotyczą wersji
po poprawce. W pozostałych zostaw puste.
{SVG_RULES.format(**self.palette)}""", ("ocen_znaki", "Zapisuje oceny logo."), JuryForm, parse,
                                [_jpeg(self._board(mark)) for mark in marks], JURY)
        except AIError as error:
            diagnostics.save(self.context.log_dir, "logo", f"ocena logo: {error}\n{error.diagnostics}")
            return marks, "Nie udało się ocenić tych logo, więc widzisz wszystkie."
        ranked = sorted((item for item in scored if not item[0].unusable), key=lambda item: -item[0].score)
        strong = [mark for verdict, mark in ranked if verdict.score >= KEEP_SCORE][:MAX_SHOWN]
        if strong:
            return strong, ""
        return [mark for _, mark in ranked[:MIN_SHOWN]], ("Żadne logo z tej rundy nie dostało mocnej oceny. Widzisz najlepsze z nich: "
                                                          "popraw je albo zamów kolejną rundę.")

    def _board(self, mark: dict) -> Image.Image:
        """Plansza dla jurora: logo na jasnym i ciemnym tle oraz awatar duży i mały."""
        def shown(kind: str, size: tuple[int, int], ground: str = WHITE) -> Image.Image:
            return _framed(logo_art.version(kind, self.subject.name, self.subject.font, self.subject.colors, _design(mark),
                                            "beside", 900).picture, size, ground)

        board = Image.new("RGB", (1024, 768), WHITE)
        board.paste(shown("main", (1024, 420)), (0, 0))
        board.paste(shown("dark", (640, 348), INK), (0, 420))
        board.paste(shown("icon", (300, 300)), (640, 444))
        board.paste(shown("icon", (60, 60)), (952, 564))
        return board

    def refine(self, mark_id: str, note: str) -> str:
        mark = next(mark for mark in self.project.marks if mark["id"] == mark_id)
        design, paint = _design(mark), self.paint
        part = design.name if design.whole else design.mark
        picture = _framed(logo_art.mark_picture(part, paint, 1200), WIDE if design.whole else (1024, 1024))
        if mark["source"] in {"image", "recraft"} and self.painter:
            task = f"{EDIT_TASK}Requested change: {note}"
            try:
                changed = self._logotype(task, picture) if design.whole else {"svg": self._painted(task, picture)}
            finally:
                self._pay()
            changed = {**self._traced(changed), "source": "image"}
        else:
            changed = {**self._redrawn(mark, design, note, picture), "source": self.source}
        _add(self.session, self.project, {**mark, **changed, "id": new_id(), "idea": f"Poprawka: {note}"[:240]})
        return ""

    def _redrawn(self, mark: dict, design: Design, note: str, picture: Image.Image) -> dict[str, str]:
        letters = (f"\n\nCały logotyp:\n{logo_art.painted(design.name, self.palette)}\nletters: kompletny nowy logotyp w tym samym "
                   "układzie współrzędnych; svg: jego przerobiona litera jako awatar." if design.whole else "")

        def parse(data: dict) -> dict[str, str]:
            form = RefinedForm.model_validate(data)
            changed = {"svg": logo_art.clean(form.svg, self.palette)}
            if design.whole:
                changed["name"] = logo_art.clean(form.letters, self.palette)
            return changed

        return self._form("logo_refine", f"""Popraw logo marki. Obraz pokazuje, jak wygląda teraz.

{self.subject.about}

{KINDS[mark.get('kind', 'symbol')]} „{mark['title']}”: {mark['idea']}
{logo_art.painted(mark['svg'], self.palette)}{letters}

Prośba użytkownika: {note}

Zmień to, o co prosi, i zachowaj resztę pomysłu. svg: kompletny nowy znak.
{SVG_RULES.format(**self.palette)}""", ("zapisz_znak", "Zapisuje poprawione logo."), RefinedForm, parse, [_jpeg(picture)])

    def _form(self, purpose: str, prompt: str, tool: tuple[str, str], model, parse: Callable[[dict], T],
              images: list[bytes] | None = None, system: str = CRAFT) -> T:
        try:
            result, completion = self.brain.structured(system, prompt, *tool, tool_schema(model), parse, images=images)
        except StructuredError as error:
            self._charge(usage.entry(self.brand_id, AGENT, purpose, error.completion))
            raise
        self._charge(usage.entry(self.brand_id, AGENT, purpose, completion))
        return result

    def _charge(self, row: Usage) -> None:
        """Zapis od razu: koszt powstał, nawet jeśli dalsza praca się nie uda. Bez marki czeka w projekcie logo."""
        if self.brand_id:
            self.session.add(row)
            self.session.commit()
            return
        self.project.usage = [*self.project.usage, row.model_dump(mode="json", exclude={"id"})]
        _save(self.session, self.project)


# --- z First Wave do marki -----------------------------------------------------------------------------------


def adopt(session: Session, draft: BrandDraft, brand: Brand) -> None:
    """Znaki ze szkicu przechodzą do Brandingu nowej marki."""
    project = project_of(session, draft)
    project.brand_id, project.draft_id, project.usage = brand.id, None, []
    session.add(project)


def ensure_idle(session: Session, draft: BrandDraft) -> None:
    if project_of(session, draft).status == "working":
        raise JobError(f"Grafik jeszcze pracuje nad logo. {FIRST_WAVE} poczeka, aż skończy.")
