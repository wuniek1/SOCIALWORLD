"""Grafiki projektów: tło bez tekstu od generatora obrazów, a tekst, kolory i logo marki nakłada Studio.

Generatory obrazów wciąż mylą litery i układ tekstu, dlatego obraz nie zawiera napisów. Studio składa grafikę
fontem marki (z polskimi znakami), więc poprawka tekstu nie wymaga nowego, płatnego obrazu.
"""

import io
import shutil
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pydantic import Field
from sqlmodel import Session, col, select

from studio.models import Brand, ProductionImage, ProductionItem, now
from studio.services import branding, costs, diagnostics, llm, notifications, usage
from studio.services.ai import AIError, StructuredError, Tolerant, tool_schema
from studio.services.credentials import connected_secret
from studio.services.jobs import STOPPED, JobContext, JobError, is_stale, launch
from studio.services.llm import Brain
from studio.services.openai import OpenAIClient
from studio.services.prompts import system_prompt

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
VIDEO = {"short_video", "long_video"}
MAX_IMAGES = 10


@dataclass(frozen=True)
class Card:
    """Tekst jednej grafiki: nagłówek, treść i numer slajdu (pusty dla pojedynczej grafiki)."""

    headline: str
    body: str
    counter: str = ""


class Visual(Tolerant):
    visual: str = Field(max_length=900)


class ArtForm(Tolerant):
    images: list[Visual] = Field(min_length=1, max_length=MAX_IMAGES)


ART_SCHEMA = tool_schema(ArtForm)


def target_size(format_key: str, platform: str) -> tuple[int, int]:
    """Rozmiar gotowej grafiki w pikselach: karuzela 4:5, pionowa okładka 9:16, miniatura YouTube 16:9."""
    if platform == "youtube" and format_key in VIDEO | {"graphics"}:
        return 1280, 720
    if format_key in VIDEO or platform == "tiktok":
        return 1080, 1920
    return 1080, 1350


def cards_of(item: ProductionItem) -> list[Card]:
    content = item.content
    if item.format in VIDEO:
        hook = content.get("hook", "")
        return [Card(content.get("script", [{}])[0].get("on_screen") or hook, "")]
    if item.format == "photos":
        return [Card("", "")]
    slides = content.get("slides") or [{"headline": content.get("hook", ""), "body": ""}]
    slides = slides[:MAX_IMAGES]
    total = len(slides)
    return [Card(s.get("headline", ""), s.get("body", ""), f"{i}/{total}" if total > 1 else "")
            for i, s in enumerate(slides, 1)]


def folder(data_dir: Path, item: ProductionItem) -> Path:
    return data_dir / "brands" / item.brand_id / "production" / str(item.id)


def images_of(session: Session, item_id: int) -> list[ProductionImage]:
    images = list(session.exec(select(ProductionImage).where(ProductionImage.item_id == item_id)
                               .order_by(col(ProductionImage.index))).all())
    stale = [image for image in images if image.status == "generating" and is_stale(image.updated_at)]
    for image in stale:
        image.status, image.error = "failed", STOPPED
        session.add(image)
    if stale:
        session.commit()
        for image in images:
            session.refresh(image)
    return images


# --- składanie grafiki ---------------------------------------------------------------------------------------


def _rgb(color: str, fallback: str) -> tuple[int, int, int]:
    value = (color or fallback).lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def _luminance(rgb: tuple[int, int, int]) -> float:
    def channel(value: int) -> float:
        value /= 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _font(path: Path | None, fallback: str, size: int) -> ImageFont.FreeTypeFont:
    if path and path.is_file():
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            pass
    return ImageFont.truetype(str(FONTS / fallback), size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}".strip()
            if draw.textlength(candidate, font=font) <= width or not line:
                line = candidate
            else:
                lines.append(line)
                line = word
        if line:
            lines.append(line)
    return lines


def _fit(draw, text: str, font_path: Path | None, fallback: str, start: int, width: int, max_lines: int):
    """Największy rozmiar fontu, przy którym tekst mieści się w zadanej liczbie linii."""
    size = start
    while True:
        font = _font(font_path, fallback, size)
        lines = _wrap(draw, text, font, width)
        if len(lines) <= max_lines or size <= 18:
            return font, lines[:max_lines]
        size -= 4


def _cover(background: Image.Image, size: tuple[int, int]) -> Image.Image:
    width, height = size
    scale = max(width / background.width, height / background.height)
    resized = background.resize((round(background.width * scale), round(background.height * scale)), Image.LANCZOS)
    left, top = (resized.width - width) // 2, (resized.height - height) // 2
    return resized.crop((left, top, left + width, top + height))


def _logo(logos: dict[str, Path | None], dark_panel: bool, box: tuple[int, int]) -> Image.Image | None:
    path = (logos.get("dark") if dark_panel else None) or logos.get("main")
    if not path:
        return None
    with Image.open(path) as mark:
        mark = mark.convert("RGBA")
    mark.thumbnail(box)
    return mark


def compose(background: bytes, size: tuple[int, int], card: Card, brand: Brand, fonts: dict[str, Path | None],
            logos: dict[str, Path | None]) -> bytes:
    """Gotowa grafika PNG: tło przycięte do rozmiaru, panel w kolorze marki z tekstem i logo, numer slajdu."""
    with Image.open(io.BytesIO(background)) as source:
        picture = _cover(source.convert("RGB"), size).convert("RGBA")
    width, height = size
    margin = round(width * 0.07)
    gap = round(height * 0.012)
    primary = _rgb(brand.colors.get("primary", ""), "#1F3A2E")
    accent = _rgb(brand.colors.get("accent", ""), "#E0A84B")
    dark_panel = _luminance(primary) < 0.4
    ink = (255, 255, 255) if dark_panel else (20, 24, 30)
    landscape = width > height
    # W pionowym wideo dół ekranu zasłaniają opis i przyciski aplikacji: tekst musi być powyżej.
    safe_bottom = round(height * 0.16) if height / width > 1.6 else 0

    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    logo = _logo(logos, dark_panel, (round(width * 0.22), round(height * (0.08 if landscape else 0.05))))
    if card.headline or card.body:
        text_width = width - 2 * margin
        head_font, head_lines = _fit(draw, card.headline, fonts.get("heading"), "DMSans-Bold.ttf",
                                     round(width * (0.06 if landscape else 0.075)), text_width, 2 if landscape else 3)
        body_font, body_lines = (None, []) if landscape or not card.body else _fit(
            draw, card.body, fonts.get("body"), "DMSans-Regular.ttf", round(width * 0.04), text_width, 5)

        def line_height(line: str, font: ImageFont.FreeTypeFont) -> int:
            return draw.textbbox((0, 0), line, font=font)[3]

        header = max(logo.height if logo else 0, 8)
        text_height = sum(line_height(line, head_font) + gap for line in head_lines)
        text_height += sum(line_height(line, body_font) + gap for line in body_lines) + (gap if body_lines else 0)
        top = height - (margin // 2 + header + gap * 2 + text_height + margin + safe_bottom)
        draw.rectangle((0, top, width, height), fill=(*primary, 232))
        bar_y = top + margin // 2 + header // 2 - 4
        draw.rectangle((margin, bar_y, margin + round(width * 0.12), bar_y + 8), fill=(*accent, 255))
        y = top + margin // 2 + header + gap * 2
        for line in head_lines:
            draw.text((margin, y), line, font=head_font, fill=ink)
            y += line_height(line, head_font) + gap
        y += gap
        for line in body_lines:
            draw.text((margin, y), line, font=body_font, fill=(*ink, 235))
            y += line_height(line, body_font) + gap
        logo_position = (width - margin - logo.width, top + margin // 2) if logo else None
    else:
        logo_position = (margin, margin) if logo else None
    if card.counter:
        counter_font = _font(fonts.get("body"), "DMSans-Bold.ttf", round(width * 0.03))
        box = draw.textbbox((0, 0), card.counter, font=counter_font)
        x, y = width - margin - box[2] - 24, margin
        draw.rounded_rectangle((x, y, x + box[2] + 24, y + box[3] + 16), radius=12, fill=(*primary, 220))
        draw.text((x + 12, y + 4), card.counter, font=counter_font, fill=ink)
    picture = Image.alpha_composite(picture, overlay)
    if logo and logo_position:
        picture.alpha_composite(logo, logo_position)

    output = io.BytesIO()
    picture.convert("RGB").save(output, "PNG")
    return output.getvalue()


def _brand_assets(session: Session, data_dir: Path, brand: Brand) -> tuple[dict, dict]:
    kit = branding.kit_of(session, brand.id)
    base = branding.folder(data_dir, brand.id)
    fonts = {role: base / getattr(kit, f"{role}_file") if getattr(kit, f"{role}_file") else None
             for role in branding.FONT_ROLES}
    logos = {kind: branding.logo_path(data_dir, brand.id, kind) for kind in ("main", "dark")}
    return fonts, logos


def recompose(session: Session, data_dir: Path, item: ProductionItem) -> None:
    """Nakłada aktualny tekst na istniejące tła (bez kosztów). Grafiki nadmiarowych slajdów znikają."""
    images = [image for image in images_of(session, item.id) if image.background]
    if not images:
        return
    brand = session.get(Brand, item.brand_id)
    fonts, logos = _brand_assets(session, data_dir, brand)
    cards = cards_of(item)
    base = folder(data_dir, item)
    for image in images:
        if image.index >= len(cards):
            _remove(base, image)
            session.delete(image)
            continue
        background = (base / image.background).read_bytes()
        (base / image.image).write_bytes(compose(background, target_size(item.format, item.platform),
                                                 cards[image.index], brand, fonts, logos))
        image.updated_at = now()
        session.add(image)
    session.commit()


def _remove(base: Path, image: ProductionImage) -> None:
    for name in (image.background, image.image):
        if name:
            (base / name).unlink(missing_ok=True)


def remove_all(session: Session, data_dir: Path, item: ProductionItem) -> None:
    for image in images_of(session, item.id):
        session.delete(image)
    shutil.rmtree(folder(data_dir, item), ignore_errors=True)


# --- generowanie ---------------------------------------------------------------------------------------------


def art_prompt(item: ProductionItem, cards: list[Card], brand: Brand) -> str:
    colors = ", ".join(f"{name} {value}" for name, value in brand.colors.items())
    slides = "\n".join(f"{i}. {card.headline} – {card.body}".strip(" –") or f"{i}. (zdjęcie bez tekstu)"
                       for i, card in enumerate(cards, 1))
    return f"""Przygotuj opisy obrazów do wygenerowania, po jednym na każdą grafikę ({len(cards)}), po angielsku.
Materiał: {item.title}. Hak: {item.content.get('hook', '')}
Teksty grafik (nakłada je Studio, NIE umieszczaj ich na obrazie):
{slides}
Wskazówki realizacyjne: {item.content.get('notes', '')}
Kolory marki: {colors or 'brak'}.

Zasady dla każdego opisu (visual):
- fotograficzna albo ilustracyjna scena pasująca do tekstu danej grafiki, w stylu spójnym dla całej serii;
- żadnych napisów, liter, cyfr, logo ani znaków wodnych na obrazie;
- spokojna dolna część kadru (ok. 40%) bez ważnych elementów, bo tam pojawi się tekst;
- kolorystyka zgodna z kolorami marki; bez rozpoznawalnych osób publicznych i bez twarzy dzieci."""


def start(context: JobContext, item_id: int, only_missing: bool, image_id: int | None = None,
          prompt: str = "") -> None:
    """Grafiki w tle: wszystkie brakujące albo jedna wskazana do ponownego wygenerowania; prompt to gotowy opis
    tła (np. z oceny wizualnej) zamiast nowego opisu od Grafika."""
    with Session(context.engine) as session:
        if connected_secret(session, context.box, "openai") is None:
            raise JobError("Podłącz OpenAI w Integracjach, żeby generować obrazy.")
        item = session.get(ProductionItem, item_id)
        problem = llm.missing(session, context.box, item.brand_id, ["graphic_designer"])
        if problem:
            raise JobError(problem)
        if item.status not in {"to_approve", "approved"}:
            raise JobError("Grafiki przygotujesz, gdy tekst materiału jest gotowy.")
        images = images_of(session, item_id)
        if any(image.status == "generating" for image in images):
            raise JobError("Grafiki już powstają. Poczekaj na wynik.")
        costs.ensure_budget(session, item.brand_id)
        cards = cards_of(item)
        existing = {image.index: image for image in images}
        if image_id is not None:
            targets = [image for image in images if image.id == image_id]
        else:
            targets = [existing.get(index) or ProductionImage(item_id=item_id, index=index)
                       for index in range(len(cards)) if not (only_missing and index in existing
                                                              and existing[index].status == "done")]
        if not targets:
            raise JobError("Wszystkie grafiki są gotowe.")
        for image in targets:
            image.status, image.error, image.updated_at = "generating", "", now()
            session.add(image)
        session.commit()
        ids = [image.id for image in targets]
    launch(context, _generate, item_id, ids, prompt)


def _generate(context: JobContext, item_id: int, image_ids: list[int], prompt: str = "") -> None:
    with Session(context.engine) as session, context.http() as http:
        item = session.get(ProductionItem, item_id)
        brand = session.get(Brand, item.brand_id)
        images = [session.get(ProductionImage, image_id) for image_id in image_ids]
        cards = cards_of(item)
        link = f"/marka/{brand.id}/produkcja?widok=projekty&projekt={item.id}"
        failed = 0
        try:
            if prompt:
                visuals = [prompt] * len(cards)
            else:
                designer, _ = llm.brain_for(session, context.box, http, brand.id, "graphic_designer")
                visuals = _art_direction(session, brand, item, cards, designer)
        except AIError as error:
            for image in images:
                image.status, image.error = "failed", str(error)
                session.add(image)
            session.commit()
            notifications.notify(session, brand.id, "production", f"Grafiki nie powstały: {item.title}", str(error),
                                 link, "error")
            session.commit()
            return
        painter = OpenAIClient(connected_secret(session, context.box, "openai"), http)
        fonts, logos = _brand_assets(session, context.data_dir, brand)
        references = branding.style_references(context.data_dir, brand.id)
        base = folder(context.data_dir, item)
        base.mkdir(parents=True, exist_ok=True)
        size = target_size(item.format, item.platform)
        for image in images:
            image.prompt = visuals[image.index] if image.index < len(visuals) else visuals[-1]
            try:
                costs.ensure_budget(session, brand.id)
                background, completion = painter.image(image.prompt, "1536x1024" if size[0] > size[1] else "1024x1536",
                                                       references=references)
                usage.record(session, brand.id, "graphic_designer", "production_image", completion)
                _remove(base, image)
                stamp = now().strftime("%Y%m%d%H%M%S")
                image.background = f"tlo-{image.index + 1}-{stamp}.png"
                image.image = f"grafika-{image.index + 1}-{stamp}.png"
                (base / image.background).write_bytes(background)
                (base / image.image).write_bytes(compose(background, size, cards[image.index], brand, fonts, logos))
                image.status, image.error = "done", ""
            except (AIError, costs.BudgetExceeded) as error:
                if isinstance(error, AIError) and error.diagnostics:
                    diagnostics.save(context.log_dir, "grafiki", error.diagnostics)
                image.status, image.error = "failed", str(error)
                failed += 1
            image.updated_at = now()
            session.add(image)
            session.commit()
        title = f"Grafiki gotowe: {item.title}" if not failed else f"Część grafik nie powstała: {item.title}"
        notifications.notify(session, brand.id, "production", title,
                             f"Gotowe: {len(images) - failed} z {len(images)}.", link, "error" if failed else "ok")
        session.commit()


def _art_direction(session: Session, brand: Brand, item: ProductionItem, cards: list[Card],
                   designer: Brain) -> list[str]:
    system = system_prompt(session, brand, "graphic_designer")
    try:
        form, completion = designer.structured(system, art_prompt(item, cards, brand), "zapisz_obrazy",
                                             "Zapisuje opisy obrazów do wygenerowania.", ART_SCHEMA,
                                             ArtForm.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, "graphic_designer", "production_art", error.completion)
        raise
    usage.record(session, brand.id, "graphic_designer", "production_art", completion)
    return [visual.visual for visual in form.images]
