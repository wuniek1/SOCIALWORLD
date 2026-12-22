"""Kreator logo: propozycje znaku, poprawki i zapis trzech wersji w Brandingu.

Znak projektuje Grafik. Prostsze, geometryczne znaki rysuje od razu jako SVG, a pomysły ilustracyjne opisuje modelowi
graficznemu OpenAI i Studio zamienia obraz na wektor. Nazwę zawsze składa Studio fontem marki, więc nie ma w niej błędów.
Kreator działa na marce (Branding) i na szkicu marki (First Wave), dlatego projekt logo ma jednego z dwóch właścicieli.
"""

import io
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, TypeVar

import httpx
from PIL import Image
from pydantic import BeforeValidator, Field
from sqlmodel import Session, select

from studio.catalog.first_wave import NAME as FIRST_WAVE
from studio.catalog.fonts import FONTS, font_file
from studio.catalog.logo import DRAWN, DRAWN_USD, MAX_MARKS, PAINTED, REFINE_USD, ROUND_USD, SOURCES
from studio.models import Brand, BrandDraft, LogoProject, new_id, now
from studio.services import branding, costs, diagnostics, llm, logo_art, notifications, usage
from studio.services.ai import AIError, Completion, StructuredError, Tolerant, tool_schema
from studio.services.credentials import connected_secret
from studio.services.jobs import STOPPED, JobContext, JobError, is_stale, launch
from studio.services.logo_art import LogoArtError
from studio.services.openai import OpenAIClient

T = TypeVar("T")
AGENT = "graphic_designer"
CRAFT = """Jesteś projektantem znaków firmowych. Twoje znaki działają w jednym kolorze, w rozmiarze 32 px i na szyldzie.

Standard pracy:
- Jeden pomysł na znak. Najlepsze łączą dwie rzeczy w jednym kształcie (np. to, co marka robi, z tym, co daje klientowi).
- Mało elementów, grube formy, wyraźna sylwetka, świadomie użyte światło wewnątrz znaku.
- Omijasz oczywistości kategorii: żarówka, glob, uścisk dłoni, listek, dymek, ogólna strzałka w górę.
- Nie naśladujesz znaków istniejących firm ani ich charakterystycznych elementów.
- W znaku nie ma nazwy ani napisów. Wyjątkiem jest pierwsza litera nazwy, jeśli to ona jest pomysłem."""
SVG_RULES = """Zasady SVG: viewBox="0 0 1000 1000", znak wypełnia ok. 80% pola i jest optycznie wyśrodkowany. Tylko path, circle,
ellipse, rect, polygon i g. Płaskie wypełnienia: {primary} (główny), {accent} (akcent, oszczędnie albo wcale) i #FFFFFF na
wycięcia. Bez tła, gradientów, cieni, tekstu, stylów i masek. Krzywe C i A z małą liczbą punktów, równe łuki, symetria
policzona ze współrzędnych, żadna część nie cieńsza niż 40 jednostek. Zanim zapiszesz ścieżkę, ustal siatkę i osie."""
PAINT_RULES = """Flat vector logo mark, a single centered symbol on a pure white background, generous margin around it.
Exactly two solid flat colors: {primary} (main) and {accent} (small accent), plus white cutouts. Bold simple shapes, crisp
edges, uniform fills. No text, no letters, no gradients, no shading, no shadows, no texture, no outline glow, no mockup,
no frame. Original design that does not resemble any existing company logo."""


class DrawnMark(Tolerant):
    title: str = Field(min_length=2, max_length=60)
    idea: str = Field(default="", max_length=240)
    svg: str = Field(min_length=20)


class PaintedMark(Tolerant):
    title: str = Field(min_length=2, max_length=60)
    idea: str = Field(default="", max_length=240)
    prompt: str = Field(min_length=20, max_length=1200)


class MarksForm(Tolerant):
    drawn: Annotated[list[DrawnMark], BeforeValidator(lambda value: value[:DRAWN] if isinstance(value, list) else value)]
    painted: list[PaintedMark] = Field(default_factory=list)


class FixedMark(Tolerant):
    number: int
    svg: str = Field(min_length=20)


class ReviewForm(Tolerant):
    fixed: list[FixedMark] = Field(default_factory=list)


class RefinedForm(Tolerant):
    svg: str = Field(min_length=20)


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
             f"Hasło: {tagline or 'brak'}\nStyl obrazów: {style or 'brak'}")
    return Subject(brand["name"], about, brand.get("colors") or {}, font or font_file(FONTS[0], "heading"))


def view(session: Session, box, project: LogoProject) -> dict:
    painter = connected_secret(session, box, "openai") is not None
    return {"status": project.status, "error": project.error, "painter": painter,
            "marks": [{"id": mark["id"], "title": mark["title"], "idea": mark["idea"], "source": SOURCES[mark["source"]]}
                      for mark in project.marks],
            "layouts": [{"key": key, "name": name} for key, name in logo_art.LAYOUTS.items()],
            "round_usd": ROUND_USD if painter else DRAWN_USD, "refine_usd": REFINE_USD}


def mark_svg(project: LogoProject, mark_id: str) -> str:
    """Rysunek znaku; pusty identyfikator to sama nazwa, bez znaku."""
    if not mark_id:
        return ""
    svg = next((mark["svg"] for mark in project.marks if mark["id"] == mark_id), None)
    if svg is None:
        raise JobError("Nie ma już tego znaku.")
    return svg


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
    subject_of(session, context.data_dir, owner)
    mark_svg(project, mark_id)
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


def _jpeg(svg: str, colors: dict[str, str], side: int = 768) -> bytes:
    """Znak na białym tle, tak jak zobaczy go odbiorca."""
    symbol = logo_art.mark_picture(svg, logo_art.paints(colors)["main"], round(side * 0.8))
    canvas = Image.new("RGB", (side, side), "white")
    canvas.paste(symbol, ((side - symbol.width) // 2, (side - symbol.height) // 2), symbol)
    buffer = io.BytesIO()
    canvas.save(buffer, "JPEG", quality=90)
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
        primary = colors.get("primary") or logo_art.INK
        self.palette = {"primary": primary, "accent": colors.get("accent") or primary}
        self.brain, _ = llm.brain_for(self.session, self.context.box, self.http, self.owner_id, AGENT)
        self.source = llm.provider_for(self.session, self.context.box, self.owner_id, AGENT)
        secret = connected_secret(self.session, self.context.box, "openai")
        self.painter = OpenAIClient(secret, self.http) if secret else None

    def propose(self) -> str:
        painted = (f"\npainted: {PAINTED} pomysły ilustracyjne (postać, przedmiot, scena w jednym kształcie), inne niż w drawn. "
                   "prompt: po angielsku, sam opis symbolu i kompozycji w 2–4 zdaniach, bez kolorów i stylu."
                   if self.painter else "\npainted: zostaw pustą listę.")
        known = ", ".join(mark["title"] for mark in self.project.marks)

        def parse(data: dict) -> tuple[list[dict], list[PaintedMark]]:
            form = MarksForm.model_validate(data)
            drawn, problem = [], ""
            for item in form.drawn:
                try:
                    drawn.append({"title": item.title, "idea": item.idea, "source": self.source,
                                  "svg": logo_art.clean(item.svg, self.palette)})
                except LogoArtError as error:
                    problem = f"drawn, znak „{item.title}”: {error}"
            if len(drawn) < 2:
                raise ValueError(problem or f"drawn: podaj {DRAWN} znaki")
            return drawn, form.painted[:PAINTED]

        drawn, ideas = self._form("logo_marks", f"""Zaprojektuj znaki dla marki.

{self.subject.about}

drawn: {DRAWN} znaki narysowane przez Ciebie jako SVG, każdy z innym pomysłem: skojarzenie z tym, co marka daje; litera albo
monogram z drugim znaczeniem; prosty układ geometryczny. title: 2–3 słowa; idea: jedno zdanie po polsku, co znak łączy.
{SVG_RULES.format(**self.palette)}{painted}
Pomysły, które już padły (podaj inne): {known or 'brak'}""", ("zapisz_znaki", "Zapisuje propozycje znaków."), MarksForm, parse)
        _add(self.session, self.project, *self._reviewed(drawn))
        failed = [problem for idea in ideas if (problem := self._painted(idea))]
        return f"Nie powstały {len(failed)} z {len(ideas)} znaków z ChatGPT. {failed[0]}" if failed else ""

    def _reviewed(self, marks: list[dict]) -> list[dict]:
        """Grafik ogląda narysowane znaki i poprawia te, w których coś się rozjechało: SVG pisze się bez podglądu."""
        def parse(data: dict) -> list[dict]:
            fixed = {item.number: item.svg for item in ReviewForm.model_validate(data).fixed}
            return [{**mark, "svg": logo_art.clean(fixed[number], self.palette)} if number in fixed else mark
                    for number, mark in enumerate(marks, 1)]

        listing = "\n\n".join(f"{number}. {mark['title']}: {mark['idea']}\n{logo_art.painted(mark['svg'], self.palette)}"
                              for number, mark in enumerate(marks, 1))
        try:
            return self._form("logo_marks", f"""Obejrzyj swoje znaki. Obrazy są w tej samej kolejności co lista.

{listing}

Sprawdź: czy pomysł jest czytelny bez opisu, czy części się stykają i są równe, czy znak nie jest krzywy, ucięty albo zbyt
drobny. fixed: tylko znaki do poprawy, number i kompletny nowy svg. Udane znaki pomiń.
{SVG_RULES.format(**self.palette)}""", ("popraw_znaki", "Zapisuje poprawione znaki."), ReviewForm, parse,
                              [_jpeg(mark["svg"], self.subject.colors) for mark in marks])
        except AIError as error:
            diagnostics.save(self.context.log_dir, "logo", f"przegląd znaków: {error}\n{error.diagnostics}")
            return marks  # pierwsza wersja znaków też jest do użycia

    def _painted(self, idea: PaintedMark) -> str:
        try:
            svg = self._traced(f"{idea.prompt}\n\n{PAINT_RULES.format(**self.palette)}")
        except (AIError, LogoArtError) as error:
            if getattr(error, "diagnostics", ""):
                diagnostics.save(self.context.log_dir, "logo", error.diagnostics)
            return str(error)
        _add(self.session, self.project, {"title": idea.title, "idea": idea.idea, "source": "image", "svg": svg})
        return ""

    def _traced(self, prompt: str, **options) -> str:
        image, completion = self.painter.image(prompt, "1024x1024", **options)
        self._record("logo_image", completion)
        return logo_art.trace(image, self.palette)

    def refine(self, mark_id: str, note: str) -> str:
        mark = next(mark for mark in self.project.marks if mark["id"] == mark_id)
        picture = _jpeg(mark["svg"], self.subject.colors, 1024)
        if mark["source"] == "image" and self.painter:
            svg = self._traced(f"Requested change: {note}\n\n{PAINT_RULES.format(**self.palette)}", references=[picture],
                               hint="Edit the attached logo mark. Keep its idea, composition and proportions, and change only "
                                    "what is requested.\n\n")
        else:
            svg = self._form("logo_refine", f"""Popraw znak marki. Obraz pokazuje, jak wygląda teraz.

{self.subject.about}

Znak „{mark['title']}”: {mark['idea']}
{logo_art.painted(mark['svg'], self.palette)}

Prośba użytkownika: {note}

Zmień to, o co prosi, i zachowaj resztę pomysłu. svg: kompletny nowy znak.
{SVG_RULES.format(**self.palette)}""", ("zapisz_znak", "Zapisuje poprawiony znak."), RefinedForm,
                             lambda data: logo_art.clean(RefinedForm.model_validate(data).svg, self.palette), [picture])
        _add(self.session, self.project, {**mark, "id": new_id(), "idea": f"Poprawka: {note}"[:240], "svg": svg})
        return ""

    def _form(self, purpose: str, prompt: str, tool: tuple[str, str], model, parse: Callable[[dict], T],
              images: list[bytes] | None = None) -> T:
        try:
            result, completion = self.brain.structured(CRAFT, prompt, *tool, tool_schema(model), parse, images=images)
        except StructuredError as error:
            self._record(purpose, error.completion)
            raise
        self._record(purpose, completion)
        return result

    def _record(self, purpose: str, completion: Completion) -> None:
        if self.project.brand_id:
            usage.record(self.session, self.project.brand_id, AGENT, purpose, completion)
            return
        row = usage.entry("", AGENT, purpose, completion)  # marki jeszcze nie ma, więc koszt czeka w projekcie logo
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
