"""Kreator logo: propozycje znaku, poprawki i zapis trzech wersji w Brandingu.

Grafik zaczyna od jednej prawdy o marce i projektuje różne rodzaje logo. Z kluczem Recraft pisze tylko krótkie
briefy, znaki rysuje Recraft w wybranym stylu, a ocenia je użytkownik. Bez niego część rysuje sam jako SVG, część maluje
ChatGPT (Studio zamienia obraz na wektor), a juror układa gotowe logo od najlepszego.
Nazwę obok znaku składa Studio z fontu; w logotypie jej litery są przerobione, więc pisownię sprawdza juror.
Kreator działa na marce (Branding) i na szkicu marki (First Wave), dlatego projekt logo ma jednego z dwóch właścicieli.
"""

import io
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal, TypeVar

import httpx
from PIL import Image, ImageOps
from pydantic import Field
from sqlmodel import Session, col, select

from studio.catalog.first_wave import FEELING_NAMES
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
    STYLE_PROMPTS,
    STYLES,
    VECTORS,
)
from studio.models import AudienceSegment, Brand, BrandDraft, LogoProject, Usage, new_id, now
from studio.services import branding, costs, diagnostics, llm, logo_art, notifications, usage
from studio.services.ai import AIError, StructuredError, Tolerant, tool_schema
from studio.services.colors import INK, WHITE
from studio.services.credentials import connected_secret
from studio.services.jobs import STOPPED, JobContext, JobError, is_stale, launch
from studio.services.logo_art import Design, LogoArtError
from studio.services.openai import OpenAIClient
from studio.services.recraft import MODEL as RECRAFT_MODEL
from studio.services.recraft import VECTOR_USD, RecraftClient, RecraftError
from studio.services.visual_prompts import References

T = TypeVar("T")
AGENT = "graphic_designer"
WIDE = (1536, 1024)  # obraz całego logotypu
MAX_PAINS = 10
ORDERS_AT_ONCE = 4  # Recraft przyjmuje do 5 zapytań na sekundę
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
VECTOR_CRAFT = """Jesteś dyrektorem artystycznym. Piszesz krótkie briefy dla grafika, który rysuje znaki firmowe.

Jak pracujesz:
- Zaczynasz od ludzi, do których mówi marka, i od jej charakteru. Dopiero potem szukasz motywu.
- Motyw to jedna konkretna rzecz, którą każdy rozpozna w sekundę bez podpisu: zwierzę, roślina, przedmiot, gest, litera.
  Znaczenie wynika z wyboru motywu i z jego postawy. Nie układasz rebusu i nie tłumaczysz symboli.
- Znak wyróżnia ujęcie: poza, kadr, proporcje i jeden charakterystyczny szczegół. Dzięki temu nie wygląda jak ikona z biblioteki.
- Kwestionujesz własne pomysły. Odpada motyw, który pasuje do każdej firmy z branży, wymaga wyjaśnienia, przeczy charakterowi
  marki, budzi niefortunne skojarzenia albo przypomina znak istniejącej firmy."""
VECTOR_KINDS = {
    "symbol": ("symbol: sam motyw jako jedna wyrazista sylwetka, bez liter",
               "Flat vector logo mark: a single bold silhouette, no lettering."),
    "emblem": ("emblemat: motyw w prostej, zamkniętej formie, np. w kole albo tarczy, bez liter",
               "Flat vector emblem logo: one motif inside a simple solid shape, no lettering."),
    "monogram": ("monogram: pierwsza litera nazwy albo inicjały, z motywem w samej literze; litera ma zostać czytelna",
                 "Flat vector monogram logo: one bold, clearly readable letterform, no other text."),
}
VECTOR_RULES = """Colors: the mark is {primary}, with one small {accent} accent, on a plain white background.
Centered, generous margin. Solid flat fills only, no gradients, no shadows, no texture, no mockup."""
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


class BriefForm(Tolerant):
    character: list[str] = Field(min_length=2)
    problems: list[str] = Field(min_length=2)
    rejected: list[str] = Field(default_factory=list)
    painted: list[PaintedMark]


class Verdict(Tolerant):
    number: int
    brand: int = Field(ge=0, le=100)
    original: int = Field(ge=0, le=100)
    mature: int = Field(ge=0, le=100)
    craft: int = Field(ge=0, le=100)
    small: int = Field(ge=0, le=100)
    unusable: bool = False
    reason: str = Field(min_length=3, max_length=200)
    svg: str = ""

    @property
    def score(self) -> float:
        """Najsłabsza cecha waży tyle co wszystkie razem: ładny ogólnik nadal jest ogólnikiem. Dlatego próg KEEP_SCORE
        jest niższy niż 75, od których juror uznaje pojedynczą cechę za dobrą."""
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
        segments = session.exec(select(AudienceSegment).where(AudienceSegment.brand_id == owner.id)
                                .order_by(col(AudienceSegment.priority))).all()
        pains = dict.fromkeys(pain for segment in segments for pain in segment.pains)
        more = f"Problemy odbiorców: {'; '.join(list(pains)[:MAX_PAINS])}" if pains else ""
    else:
        brand, tagline, style = (owner.choice.get(key) or "" for key in ("brand", "tagline", "style_note"))
        font = font_file(owner.choice.get("heading_font", ""), "heading")
        if not brand or not brand.get("name", "").strip():
            raise JobError("Najpierw wybierz nazwę marki.")
        feelings = ", ".join(FEELING_NAMES[key] for key in owner.brief.get("feelings", []))
        more = (f"Pomysł właściciela: {owner.brief['idea']}\nCo wyróżnia: {owner.brief.get('edge') or 'brak'}\n"
                f"Charakter: {feelings or 'brak'}")
    about = (f"Nazwa: {brand['name']}\nCo robi: {brand.get('niche', '')}\nOdbiorcy: {brand.get('audience', '')}\n"
             f"Głos marki: {brand.get('voice_do', '') or 'brak'}\n"
             f"Czego marka unika: {brand.get('voice_avoid', '') or 'brak'}\nHasło: {tagline or 'brak'}\nStyl obrazów: {style or 'brak'}\n{more}")
    return Subject(brand["name"], about, brand.get("colors") or {}, font or font_file(FONTS[0], "heading"))


def view(session: Session, box, project: LogoProject) -> dict:
    artist = next((provider for provider in ("recraft", "openai") if connected_secret(session, box, provider)), "claude")
    return {"status": project.status, "error": project.error, "artist": artist,
            "marks": [{"id": mark["id"], "title": mark["title"], "idea": mark["idea"], "whole": _design(mark).whole,
                       **{key: mark.get(key, default) for key, default in UNJUDGED.items()},
                       "past": mark.get("round", 0) < _last_round(project),
                       "source": f"{KINDS[mark.get('kind', 'symbol')]} · {SOURCES[mark['source']]}"} for mark in project.marks],
            "layouts": [{"key": key, "name": name} for key, name in logo_art.LAYOUTS.items()],
            "round_usd": ROUND_USD[artist], "refine_usd": REFINE_USD,
            "styles": [asdict(style) for style in STYLES] if artist == "recraft" else []}


UNJUDGED = {"score": None, "reason": "", "weak": False, "aside": False}  # np. logo po poprawce użytkownika


def _last_round(project: LogoProject) -> int:
    return max((mark.get("round", 0) for mark in project.marks), default=0)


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


def begin(context: JobContext, session: Session, owner: Brand | BrandDraft, mark_id: str = "", note: str = "",
          style: str = "") -> LogoProject:
    """Zleca nową rundę znaków (style: klucz z STYLES dla Recraft) albo, z mark_id, poprawkę jednego z nich."""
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
    launch(context, execute, project.id, mark_id, note, style)
    session.refresh(project)
    return project


def execute(context: JobContext, project_id: str, mark_id: str, note: str, style: str) -> None:
    with Session(context.engine) as session, context.http() as http:
        project = session.get(LogoProject, project_id)
        try:
            owner = session.get(Brand, project.brand_id) if project.brand_id else session.get(BrandDraft, project.draft_id)
            subject = subject_of(session, context.data_dir, owner)
            studio = Studio(context, session, http, project, subject, owner.id, style)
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


def _kinds(kinds: tuple[str, ...]) -> str:
    return "\n".join(f"- {kind}: {KIND_RULES[kind]}" for kind in kinds)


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
    style: str = ""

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
        self.recraft = RecraftClient(recraft, self.http) if recraft else None
        self.painted = PAINTED if openai else ()

    def propose(self) -> str:
        if self.recraft:
            ideas = self._brief()
            shown, failed = self._illustrated(ideas, self._vector)
            if not shown:
                raise LogoArtError(f"Nie powstało żadne logo. {failed[0]}")
            note = ""  # tych znaków juror nie ocenia: wybiera użytkownik
        else:
            drawn, ideas = self._ideas()
            marks, failed = self._illustrated(ideas, self._image)
            shown, note = self._judged(drawn + marks)
        current = _last_round(self.project) + 1
        _add(self.session, self.project, *({**mark, "round": current} for mark in shown))
        if failed:
            return f"Nie powstały {len(failed)} z {len(ideas)} pomysłów na logo. {failed[0]}"
        return note

    def _known(self) -> str:
        return "\n".join(f"- {mark['title']}" + (f": {mark['reason']}" if mark.get("reason") else "")
                         for mark in self.project.marks) or "brak"

    def _brief(self) -> list[PaintedMark]:
        """Opisy znaków dla Recraft. Najpierw bezpłatne sprawdzenie salda, żeby opisy nie powstały na darmo."""
        if self.recraft.balance() < (needed := len(VECTORS) * VECTOR_USD):
            amount = f"{needed:.2f}".replace(".", ",")
            raise RecraftError(f"Na saldzie API Recraft jest mniej niż {amount} USD, a tyle kosztują znaki jednej rundy. "
                               "Doładuj saldo i spróbuj ponownie.")
        style = next(style for style in STYLES if style.key == self.style)

        def parse(data: dict) -> list[PaintedMark]:
            form = BriefForm.model_validate(data)
            if (kinds := sorted(item.kind for item in form.painted)) != sorted(VECTORS):
                raise ValueError(f"painted: podaj dokładnie {', '.join(VECTORS)}, a nie {', '.join(kinds)}")
            return form.painted

        return self._form("logo_marks", f"""Napisz briefy {len(VECTORS)} znaków dla marki. Nazwa stanie obok znaku, złożona fontem marki.

{self.subject.about}

character: 3 pary „cecha, ale bez jej złej strony”, np. „siła, ale bez agresji”. Wynikają z opisu marki.
problems: 3 konkretne sytuacje, z którymi przychodzą ci ludzie, ich językiem.
rejected: motywy, które odrzucasz, każdy z krótkim powodem.
painted: {len(VECTORS)} różne motywy, w kolejności: {', '.join(VECTORS)}.
{chr(10).join(f"- {rule}" for rule, _ in VECTOR_KINDS.values())}
title: 2–3 słowa. idea: jedno zdanie po polsku: co widać i dlaczego pasuje do tych ludzi. Bez pochwał.
prompt: po angielsku, 30–60 słów, tylko to, co widać: motyw, poza albo ujęcie, główne kształty, jeden charakterystyczny
szczegół i miejsce akcentu. Zwykłe słowa zamiast metafor i nazw uczuć. Litery monogramu w cudzysłowie. Studio samo dopisze
kolory, tło i styl „{style.name}” ({style.hint}), więc dobierz motywy, które dobrze w nim wyjdą.

Pomysły, które już padły (podaj inne):
{self._known()}""", ("zapisz_brief", "Zapisuje briefy znaków."), BriefForm, parse, system=VECTOR_CRAFT)

    def _ideas(self) -> tuple[list[dict], list[PaintedMark]]:
        """Logo narysowane przez dyrektora artystycznego i opisy tych, które narysuje model graficzny."""
        subject = self.subject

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
        return self._form("logo_marks", f"""Zaprojektuj logo marki. Obraz pokazuje nazwę złożoną fontem marki.

{subject.about}

promise: jedno zdanie, co ta marka obiecuje i czego konkurent nie mógłby o sobie powiedzieć. Każdy pomysł ma z niego wynikać.
rejected: pierwsze skojarzenia, które odrzucasz jako sztampowe, żeby do nich nie wrócić.
title: 2–3 słowa. idea: jedno zdanie po polsku: co widać i co to mówi o tej marce.

{self._drawn_task()}

{self._painted_task()}

Pomysły, które już padły, z uwagami jurora (podaj inne i nie powtarzaj tych błędów):
{self._known()}""", ("zapisz_znaki", "Zapisuje propozycje logo."), MarksForm, parse,
                          [_jpeg(_framed(logo_art.picture(name, self.paint, 1000), (1200, 400)))])

    def _drawn_task(self) -> str:
        weight = round(1000 * logo_art.stem(self.subject.font) / 1.9)  # znak obok nazwy ma wysokość 1,9 wersalika
        return f"""drawn: po jednym logo z każdego rodzaju, narysowane przez Ciebie:
{_kinds(DRAWN)}
svg: znak, a w wordmark sama przerobiona litera jako awatar. Pionowa kreska liter nazwy ma w skali znaku ok. {weight} jednostek:
trzymaj się tej grubości albo jej wielokrotności, a zakończenia i łuki dopasuj do kroju.
{SVG_RULES.format(**self.palette)}
font, upper, tracking: litery nazwy obok znaku (nie dotyczy wordmark). Pusty font to font marki; inny tylko wtedy, gdy znak
tego wymaga: {', '.join(FONTS)}. upper: wersaliki; tracking: odstęp w tysięcznych stopnia pisma.
hidden, letters: tylko wordmark. letters to SVG z nowymi kształtami w układzie współrzędnych liter poniżej (viewBox ma objąć te
pola, y rośnie w dół, linia pisma to y=0), a hidden to numery liter, które te kształty zastępują. Nazwa ma zostać czytelna.
{logo_art.letter_sheet(self.subject.name, self.subject.font)}"""

    def _painted_task(self) -> str:
        if not self.painted:
            return "painted: zostaw pustą listę."
        return f"""painted: po jednym logo z każdego rodzaju, inne pomysły niż w drawn. Namaluje je model graficzny:
{_kinds(self.painted)}
prompt: po angielsku, 3–6 zdań dla ilustratora, który nie zna marki: co dokładnie przedstawia sylwetka, z jakich brył i łuków
się składa, gdzie spotykają się oba znaczenia, co rysuje światło w środku, gdzie leży akcent i jaka jest grubość form (jak
litery nazwy). W wordmark: która litera się zmienia i jak. Bez kolorów i ogólnych pochwał."""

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

    def _illustrated(self, ideas: list[PaintedMark], order: Callable[[PaintedMark], dict]) -> tuple[list[dict], list[str]]:
        """Logo z modelu graficznego, zamawiane równolegle; druga lista to powody, dla których któreś nie powstało."""
        marks, failed = [], []
        with ThreadPoolExecutor(ORDERS_AT_ONCE) as pool:
            orders = [pool.submit(order, idea) for idea in ideas]
        self._pay()
        for idea, drawing in zip(ideas, orders, strict=True):
            try:
                marks.append({"kind": idea.kind, "title": idea.title, "idea": idea.idea, "text": self.subject.name,
                              "source": "recraft" if self.recraft else "image", **self._traced(drawing.result())})
            except (AIError, LogoArtError) as error:
                if getattr(error, "diagnostics", ""):
                    diagnostics.save(self.context.log_dir, "logo", error.diagnostics)
                failed.append(str(error))
        return marks, failed

    # Zlecenia u dostawców działają w osobnym wątku, więc nie dotykają bazy, a rachunki czekają na _pay.

    def _vector(self, idea: PaintedMark) -> dict[str, str]:
        prompt = "\n".join((VECTOR_KINDS[idea.kind][1], idea.prompt, STYLE_PROMPTS[self.style], VECTOR_RULES.format(**self.palette)))
        svg, usd = self.recraft.vector(prompt, list(self.palette.values()))
        self.bills.append(Usage(brand_id=self.brand_id, agent_key=AGENT, provider="recraft", model=RECRAFT_MODEL,
                                purpose="logo_image", usd=usd))
        return {"svg": svg}

    def _image(self, idea: PaintedMark) -> dict[str, bytes]:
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
                                               IMAGE_QUALITY, References(base=[_jpeg(reference)] if reference else []))
        self.bills.append(usage.entry(self.brand_id, AGENT, "logo_image", completion))
        return image

    def _pay(self) -> None:
        while self.bills:
            self._charge(self.bills.pop())

    def _traced(self, images: dict[str, bytes | str]) -> dict[str, str]:
        return {part: (logo_art.clean if isinstance(image, str) else logo_art.trace)(image, self.palette)
                for part, image in images.items()}

    def _judged(self, marks: list[dict]) -> tuple[list[dict], str]:
        """Juror ogląda gotowe logo, poprawia te z usterką wykonania i układa je od najlepszego. Użytkownik zapłacił za całą
        rundę, więc słabsze też zostają, z oceną i powodem."""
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
reason: jedno krótkie zdanie po polsku do właściciela marki: co przesądziło o ocenie.
unusable: true, gdy nazwa ma błąd, brakuje litery, trudno ją przeczytać albo rysunek jest uszkodzony.
svg: kompletny poprawiony znak, tylko gdy ma SVG na liście, pomysł jest mocny, a zawodzi wykonanie; wtedy oceny dotyczą wersji
po poprawce. W pozostałych zostaw puste.
{SVG_RULES.format(**self.palette)}""", ("ocen_znaki", "Zapisuje oceny logo."), JuryForm, parse,
                                [_jpeg(self._board(mark)) for mark in marks], JURY)
        except AIError as error:
            diagnostics.save(self.context.log_dir, "logo", f"ocena logo: {error}\n{error.diagnostics}")
            return marks, "Nie udało się ocenić tych logo, więc widzisz wszystkie."
        scored.sort(key=lambda item: (item[0].unusable, -item[0].score))
        strong = sum(not verdict.unusable and verdict.score >= KEEP_SCORE for verdict, _ in scored)
        shown = min(strong, MAX_SHOWN) or MIN_SHOWN
        return [{**mark, "score": round(verdict.score), "reason": verdict.reason, "weak": place >= strong, "aside": place >= shown}
                for place, (verdict, mark) in enumerate(scored)], ""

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
        _add(self.session, self.project, {**mark, **changed, **UNJUDGED, "id": new_id(), "round": _last_round(self.project),
                                          "idea": f"Poprawka: {note}"[:240]})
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
