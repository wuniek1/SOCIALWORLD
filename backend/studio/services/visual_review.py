"""Ocena wizualna gotowego materiału: GPT-6.3 Astra ogląda grafiki albo klatki rolki obok wzorców stylu marki.

Wynik to ocena 0–100, podsumowanie i konkretne uwagi do grafik lub scen. Uwaga dotycząca samego obrazu ma nowy
opis dla generatora, więc poprawka to jedno kliknięcie: nowe tło grafiki albo nowe ujęcie sceny z tym opisem.
"""

import io

from PIL import Image
from pydantic import Field
from sqlmodel import Session, select

from studio.models import Brand, ProductionItem, VisualReview, now
from studio.services import (
    branding,
    costs,
    diagnostics,
    graphics,
    montage,
    notifications,
    recordings,
    subjects,
    usage,
    video,
)
from studio.services.ai import AIError, StructuredError, Tolerant, tool_schema
from studio.services.credentials import connected_secret
from studio.services.jobs import STOPPED, JobContext, JobError, is_stale, launch
from studio.services.openai import OpenAIClient
from studio.services.prompts import system_prompt

KINDS = {"graphics": "grafiki", "video": "rolka"}
REVIEW_REFERENCES = 2  # wzorce stylu do porównania: więcej podnosi koszt, a nie poprawia oceny
REVIEW_SIDE = 1024


class Issue(Tolerant):
    target: int | None = Field(default=None, ge=1, le=20)
    problem: str = Field(min_length=3, max_length=400)
    fix: str = Field(default="", max_length=400)
    prompt: str = Field(default="", max_length=1200)


class ReviewForm(Tolerant):
    score: int = Field(ge=0, le=100)
    summary: str = Field(min_length=3, max_length=800)
    issues: list[Issue] = Field(default_factory=list, max_length=10)


SCHEMA = tool_schema(ReviewForm)


def review_of(session: Session, item_id: int, kind: str) -> VisualReview | None:
    review = session.exec(select(VisualReview).where(VisualReview.item_id == item_id,
                                                     VisualReview.kind == kind)).first()
    if review and review.status == "generating" and is_stale(review.updated_at):
        review.status, review.error = "failed", STOPPED
        session.add(review)
        session.commit()
    return review


def material_of(session: Session, item: ProductionItem, kind: str) -> str:
    """Wersja materiału: znacznik zmiany gotowych grafik albo gotowej rolki; pusta, gdy nie ma czego oceniać."""
    if kind == "video":
        current = video.video_of(session, item.id)
        return current.video_file if current and current.video_file else ""
    done = [image for image in graphics.images_of(session, item.id) if image.status == "done"]
    return ",".join(f"{image.id}@{image.updated_at.isoformat()}" for image in done)


def view(session: Session, item: ProductionItem, kind: str) -> dict | None:
    review = review_of(session, item.id, kind)
    if review is None:
        return None
    return {"status": review.status, "error": review.error, "score": review.score, "summary": review.summary,
            "issues": review.issues, "updated_at": review.updated_at,
            "outdated": review.status == "done" and review.material != material_of(session, item, kind)}


def start(context: JobContext, item_id: int, kind: str) -> None:
    with Session(context.engine) as session:
        item = session.get(ProductionItem, item_id)
        if connected_secret(session, context.box, "openai") is None:
            raise JobError("Podłącz OpenAI w Integracjach: ocenę wizualną robi GPT-6.3 Astra.")
        if not material_of(session, item, kind):
            raise JobError("Najpierw przygotuj grafiki." if kind == "graphics" else "Najpierw przygotuj wideo.")
        review = review_of(session, item_id, kind)
        if review and review.status == "generating":
            raise JobError("Ocena już trwa. Poczekaj na wynik.")
        costs.ensure_budget(session, item.brand_id)
        review = review or VisualReview(item_id=item_id, kind=kind)
        review.status, review.error, review.updated_at = "generating", "", now()
        session.add(review)
        session.commit()
        session.refresh(review)
    launch(context, _run, review.id)


def _run(context: JobContext, review_id: int) -> None:
    with Session(context.engine) as session, context.http() as http:
        review = session.get(VisualReview, review_id)
        item = session.get(ProductionItem, review.item_id)
        brand = session.get(Brand, item.brand_id)
        link = f"/marka/{brand.id}/produkcja?widok=projekty&projekt={item.id}"
        material = material_of(session, item, review.kind)
        try:
            pictures, description = (_video_material(session, context, item) if review.kind == "video"
                                     else _graphics_material(session, context, item))
            references = [_jpeg(image) for image in
                          branding.style_references(context.data_dir, brand.id)[:REVIEW_REFERENCES]]
            kept = subjects.photos(context.data_dir, subjects.chosen(session, item), REVIEW_SIDE)
            reviewer = OpenAIClient(connected_secret(session, context.box, "openai"), http)
            try:
                form, completion = reviewer.structured(
                    system_prompt(session, brand, "quality_control"),
                    _prompt(item, review.kind, description, len(references), len(kept),
                            len(pictures)),
                    "zapisz_ocene_wizualna", "Zapisuje ocenę wizualną materiału.", SCHEMA, ReviewForm.model_validate,
                    images=[*references, *kept, *pictures])
            except StructuredError as error:
                usage.record(session, brand.id, "quality_control", "visual_review", error.completion)
                raise
            usage.record(session, brand.id, "quality_control", "visual_review", completion)
        except (AIError, montage.MontageError, costs.BudgetExceeded) as error:
            details = getattr(error, "diagnostics", "")
            if details:
                diagnostics.save(context.log_dir, "ocena", details)
            review.status, review.error, review.updated_at = "failed", str(error), now()
            session.add(review)
            notifications.notify(session, brand.id, "production", f"Ocena wizualna nie powstała: {item.title}",
                                 str(error), link, "error")
            session.commit()
            return
        limit = len(pictures)
        review.status, review.score, review.summary, review.material = "done", form.score, form.summary, material
        review.issues = [{**issue.model_dump(), "target": issue.target if issue.target and issue.target <= limit
                          else None} for issue in form.issues]
        review.updated_at = now()
        session.add(review)
        notifications.notify(session, brand.id, "production",
                             f"Ocena wizualna ({KINDS[review.kind]}): {item.title} – {form.score}/100",
                             form.summary, link)
        session.commit()


def _jpeg(content: bytes) -> bytes:
    with Image.open(io.BytesIO(content)) as image:
        picture = image.convert("RGB")
    picture.thumbnail((REVIEW_SIDE, REVIEW_SIDE))
    buffer = io.BytesIO()
    picture.save(buffer, "JPEG", quality=85)
    return buffer.getvalue()


def _graphics_material(session: Session, context: JobContext, item: ProductionItem) -> tuple[list[bytes], str]:
    base = graphics.folder(context.data_dir, item)
    images = [image for image in graphics.images_of(session, item.id) if image.status == "done"]
    cards = graphics.cards_of(item)
    lines = [f"Grafika {number}: tekst „{cards[image.index].headline}” | opis tła: {image.prompt}"
             for number, image in enumerate(images, 1)]
    return [_jpeg((base / image.image).read_bytes()) for image in images], "\n".join(lines)


def _video_material(session: Session, context: JobContext, item: ProductionItem) -> tuple[list[bytes], str]:
    current = video.video_of(session, item.id)
    scenes = current.plan["scenes"]
    times, position = [], 0.0
    for scene in scenes:
        times.append(position + recordings.length(scene) / 2)
        position += recordings.length(scene)
    path = video.folder(context.data_dir, item) / current.video_file
    lines = [f"Scena {scene['index'] + 1} ({recordings.length(scene):.1f} s, "
             f"{'materiał z biblioteki' if scene['source'] == 'material' else 'klip AI'}): "
             f"lektor „{scene['voice']}” | opis ujęcia: {scene['visual']}" for scene in scenes]
    return montage.frames(path, times), "\n".join(lines)


def _prompt(item: ProductionItem, kind: str, description: str, references: int, kept: int, pictures: int) -> str:
    what = "grafiki" if kind == "graphics" else "klatki ze środka kolejnych scen gotowej rolki (z napisami i logo)"
    unit = "grafiki" if kind == "graphics" else "sceny"
    order = (f"Pierwsze {references} obrazy to wzorce stylu marki. " if references else "") + \
        (f"Kolejne {kept} to zdjęcia prawdziwego obiektu, osoby albo miejsca do zachowania. " if kept else "") + \
        f"Kolejne {pictures} to {what}, w kolejności."
    faithful = """- wierność: porównaj materiał ze zdjęciami do zachowania. Inna twarz, kształt, liczba elementów albo oznaczenie
  to najwyżej 59 i osobna uwaga: co dokładnie się różni. W jej prompt napisz „from the reference photos” i nazwij tę cechę;
""" if kept else ""
    ending = ", na końcu jedno zdanie o ruchu motywu i kamery" if kind == "video" else ""
    return f"""Oceń wizualnie gotowy materiał „{item.title}” ({item.format}, {item.platform}) jak wymagający
dyrektor kreatywny marki, który widzi go pierwszy raz na telefonie, między cudzymi postami. {order}

Materiał:
{description}

Sprawdź:
- czy obraz przyciąga uwagę od pierwszej klatki lub grafiki i pasuje do tekstu;
- charakter marki i spójność między {unit}. Wzorce i opis stylu to punkt wyjścia: inny wygląd nie jest błędem, jeśli
  służy tematowi i nadal pasuje do marki;
- czytelność tekstu i napisów: kontrast, wielkość, strefy zasłaniane przez aplikację serwisu (przyciski po
  prawej, zakładki u góry, opis u dołu); napisy w rolkach: najwyżej kilka słów naraz, nie na twarzy;
- pomysł: czy obraz dopowiada tekst i czy mógłby należeć tylko do tej marki, czy wygląda jak zdjęcie z banku;
{faithful}- błędy AI: zniekształcone dłonie i twarze, przypadkowe litery lub logo w obrazie;
- naturalność: czy uwierzysz, że ktoś to naprawdę nagrał albo sfotografował? Zbyt idealne, czyli wygładzona skóra, światło bez
  źródła, sterylne wnętrze, poza do obiektywu albo filmowy połysk przy zwykłej rozmowie, to najwyżej 69 i osobna uwaga. W jej prompt opisz
  tę samą scenę zwyczajnie. Nie dotyczy tematów, które mają być dopracowane, na przykład produktu, ani ilustracji i 3D;
- jakość kompozycji i kadru.
Zasady:
- score 0–100 według skali ze standardu; błąd AI widoczny na telefonie albo nieczytelny tekst to najwyżej 59;
- summary: 1–3 zdania po polsku;
- issues: najważniejsze konkretne problemy, po polsku; target to numer {unit} (od 1) albo puste dla całości;
- fix: co zmienić, jednym zdaniem;
- prompt: tylko gdy problem dotyczy samego obrazu tła lub ujęcia; nowy pełny opis sceny po angielsku,
  50–110 słów: motyw nazwany jak przez znawcę, materiały i stan, co się dzieje, miejsce,
  plan i kąt{ending}.
  Styl serii oraz zakaz napisów i logo dopisuje Studio; w innym razie puste.
Nie wymyślaj problemów: jeśli materiał jest dobry, zwróć wysoką ocenę i mało uwag."""


def remove_all(session: Session, item: ProductionItem) -> None:
    for review in session.exec(select(VisualReview).where(VisualReview.item_id == item.id)).all():
        session.delete(review)
