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

from studio.catalog.design import Tuning, uppercase
from studio.catalog.fonts import FOLDER as FONT_FOLDER
from studio.catalog.layouts import DEFAULT_LAYOUT, LAYOUTS
from studio.catalog.prompt_examples import PICTURE
from studio.models import Brand, ProductionImage, ProductionItem, ProductionSettings, now
from studio.services import (
    branding,
    costs,
    diagnostics,
    direction,
    llm,
    motion,
    notifications,
    prompt_check,
    subjects,
    usage,
    visual_prompts,
)
from studio.services.ai import AIError, StructuredError, Tolerant, tool_schema
from studio.services.colors import luminance, rgb
from studio.services.credentials import connected_secret
from studio.services.higgsfield import IMAGE_TO_VIDEO, HiggsfieldClient
from studio.services.jobs import STOPPED, JobContext, JobError, is_stale, launch
from studio.services.llm import Brain
from studio.services.montage import MontageError
from studio.services.openai import OpenAIClient
from studio.services.prompts import system_prompt

DEFAULT_TUNING = Tuning()
VIDEO = {"short_video", "long_video"}
MAX_IMAGES = 10


@dataclass(frozen=True)
class Card:
    """Tekst jednej grafiki: nagłówek, treść i numer slajdu (pusty dla pojedynczej grafiki)."""

    headline: str
    body: str
    counter: str = ""


class Visual(Tolerant):
    visual: str = Field(max_length=1200)


class ArtForm(Tolerant):
    style: str = Field(min_length=20, max_length=600)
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
    stale = [image for image in images if "generating" in (image.status, image.motion_status) and is_stale(image.updated_at)]
    for image in stale:
        if image.status == "generating":
            image.status, image.error = "failed", STOPPED
        else:
            image.motion_status, image.motion_error = "failed", STOPPED
        session.add(image)
    if stale:
        session.commit()
        for image in images:
            session.refresh(image)
    return images


# --- składanie grafiki ---------------------------------------------------------------------------------------


def _font(path: Path | None, fallback: str, size: int) -> ImageFont.FreeTypeFont:
    if path and path.is_file():
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            pass
    return ImageFont.truetype(str(FONT_FOLDER / fallback), size)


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


def _logo(logos: dict[str, Path | io.BytesIO | None], dark_panel: bool, box: tuple[int, int]) -> Image.Image | None:
    path = (logos.get("dark") if dark_panel else None) or logos.get("main")
    if not path:
        return None
    with Image.open(path) as mark:
        mark = mark.convert("RGBA")
    mark.thumbnail(box)
    return mark


@dataclass(frozen=True)
class Safe:
    """Marginesy, których nie zasłaniają przyciski i opisy aplikacji, w pikselach."""

    top: int
    right: int
    bottom: int
    left: int


def safe_area(size: tuple[int, int]) -> Safe:
    width, height = size
    margin = round(width * 0.07)
    if height / width > 1.6:  # pion 9:16: zakładki u góry, opis u dołu, przyciski po prawej
        return Safe(round(height * 0.12), round(width * 0.16), round(height * 0.2), margin)
    return Safe(margin, margin, margin, margin)


@dataclass
class _Block:
    head_font: ImageFont.FreeTypeFont
    head_lines: list[str]
    body_font: ImageFont.FreeTypeFont | None
    body_lines: list[str]
    gap: int

    def height(self, draw: ImageDraw.ImageDraw) -> int:
        lines = [(line, self.head_font) for line in self.head_lines] + \
            [(line, self.body_font) for line in self.body_lines]
        return sum(draw.textbbox((0, 0), line, font=font)[3] + self.gap for line, font in lines) + \
            (self.gap if self.body_lines else 0)

    def draw(self, draw: ImageDraw.ImageDraw, x: int, y: int, width: int, ink: tuple, center: bool = False) -> int:
        for lines, font, alpha in ((self.head_lines, self.head_font, 255), (self.body_lines, self.body_font, 235)):
            for line in lines:
                left = x + (width - draw.textlength(line, font=font)) / 2 if center else x
                draw.text((left, y), line, font=font, fill=(*ink, alpha))
                y += draw.textbbox((0, 0), line, font=font)[3] + self.gap
            y += self.gap if lines is self.head_lines and self.body_lines else 0
        return y


def _block(draw, card: Card, fonts: dict[str, Path | None], width: int, size: tuple[int, int], scale: float = 1.0,
           head_lines: int = 3, uppercase: bool = False) -> _Block:
    """Nagłówek i treść dopasowane do szerokości; miniatura (poziom) mieści tylko nagłówek."""
    landscape = size[0] > size[1]
    headline = card.headline.upper() if uppercase else card.headline
    head_font, heads = _fit(draw, headline, fonts.get("heading"), "DMSans-Bold.ttf",
                            round(size[0] * (0.06 if landscape else 0.075) * scale), width, head_lines)
    body_font, bodies = (None, []) if landscape or not card.body else _fit(
        draw, card.body, fonts.get("body"), "DMSans-Regular.ttf", round(size[0] * 0.04), width, 5)
    return _Block(head_font, heads, body_font, bodies, round(size[1] * 0.012))


def compose(background: bytes, size: tuple[int, int], card: Card, brand: Brand, fonts: dict[str, Path | None],
            logos: dict[str, Path | None], layout: str = DEFAULT_LAYOUT, tuning: Tuning = DEFAULT_TUNING) -> bytes:
    """Gotowa grafika PNG w układzie marki: tło przycięte do rozmiaru i warstwa z tekstem, akcentem i logo."""
    picture = Image.alpha_composite(cover(background, size),
                                    layer(size, card, brand, fonts, logos, layout, tuning))
    output = io.BytesIO()
    picture.convert("RGB").save(output, "PNG")
    return output.getvalue()


def cover(background: bytes, size: tuple[int, int]) -> Image.Image:
    with Image.open(io.BytesIO(background)) as source:
        return _cover(source.convert("RGB"), size).convert("RGBA")


def layer(size: tuple[int, int], card: Card, brand: Brand, fonts: dict[str, Path | None],
          logos: dict[str, Path | None], layout: str = DEFAULT_LAYOUT, tuning: Tuning = DEFAULT_TUNING) -> Image.Image:
    """Przezroczysta warstwa nad tłem: tekst fontem marki, pola i przyciemnienia układu, akcent, logo i numer
    slajdu, poza strefami zasłanianymi przez aplikacje serwisów. Animacja grafiki porusza nią osobno od tła."""
    width, height = size
    safe = safe_area(size)
    primary = rgb(brand.colors.get("primary", ""), "#1F3A2E")
    accent = rgb(brand.colors.get("accent", ""), "#E0A84B")
    dark = luminance(primary) < 0.4
    overlay = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    text_width = width - safe.left - safe.right
    bar = (round(width * 0.12), max(6, round(height * 0.006)))
    landscape = width > height
    logo_box = (round(width * 0.22), round(height * (0.08 if landscape else 0.05)))
    has_text = bool(card.headline or card.body)
    layout = layout if layout in LAYOUTS else DEFAULT_LAYOUT
    lines = 2 if landscape else 3
    scale, shade = tuning.text_scale, tuning.shade

    def caps(default: bool) -> bool:
        return uppercase(tuning.headline_case, default)

    def alpha(value: int) -> int:
        return max(0, min(255, round(value * shade)))
    counter_font = _font(fonts.get("body"), "DMSans-Bold.ttf", round(width * 0.03))
    counter_box = draw.textbbox((0, 0), card.counter, font=counter_font) if card.counter else (0, 0, 0, 0)
    below_counter = safe.top + (counter_box[3] + 16 + round(height * 0.02) if card.counter else 0)

    if not has_text:
        logo = _logo(logos, True, logo_box)
        logo_position = (safe.left, safe.top) if logo else None
    elif layout == "editorial":
        shade = Image.linear_gradient("L").rotate(180).resize((width, round(height * 0.65)))
        overlay.paste(Image.new("RGBA", shade.size, (0, 0, 0, 255)), (0, 0), shade.point(lambda v: min(255, v * 0.8 * tuning.shade)))
        logo = _logo(logos, True, logo_box)
        logo_position = (safe.left, safe.top) if logo else None
        y = max(below_counter, safe.top + (logo.height + round(height * 0.02) if logo else 0))
        block = _block(draw, card, fonts, text_width, size, scale=1.2 * scale, head_lines=lines, uppercase=caps(False))
        y = block.draw(draw, safe.left, y, text_width, (255, 255, 255))
        draw.rectangle((safe.left, y, safe.left + bar[0], y + bar[1]), fill=(*accent, 255))
    elif layout == "statement":
        overlay.paste(Image.new("RGBA", size, (*primary, alpha(165))), (0, 0))
        ink = (255, 255, 255) if dark else (20, 24, 30)
        block = _block(draw, card, fonts, text_width, size, scale=1.35 * scale, head_lines=lines + 1,
                       uppercase=caps(True))
        total = block.height(draw) + bar[1] * 4
        y = safe.top + (height - safe.top - safe.bottom - total) // 2
        center = safe.left + text_width // 2
        draw.rectangle((center - bar[0] // 2, y, center + bar[0] // 2, y + bar[1]), fill=(*accent, 255))
        block.draw(draw, safe.left, y + bar[1] * 4, text_width, ink, center=True)
        logo = _logo(logos, dark, logo_box)
        logo_position = (center - logo.width // 2, height - safe.bottom - logo.height) if logo else None
    elif layout == "split":
        ink = (255, 255, 255) if dark else (20, 24, 30)
        logo = _logo(logos, dark, logo_box)
        if landscape:  # miniatura: obraz po lewej, pole marki po prawej
            split = round(width * 0.56)
            draw.rectangle((split, 0, width, height), fill=(*primary, 255))
            inner = width - split - safe.left - safe.right
            block = _block(draw, card, fonts, inner, size, scale=0.85 * scale, head_lines=4, uppercase=caps(False))
            y = (height - block.height(draw)) // 2
            draw.rectangle((split + safe.left, y - bar[1] * 4, split + safe.left + bar[0], y - bar[1] * 3),
                           fill=(*accent, 255))
            block.draw(draw, split + safe.left, y, inner, ink)
            logo_position = (split + safe.left, safe.top) if logo else None
        else:
            block = _block(draw, card, fonts, text_width, size, scale=scale, head_lines=lines, uppercase=caps(False))
            split = min(round(height * 0.58), height - safe.bottom - block.height(draw) - round(height * 0.08))
            draw.rectangle((0, split, width, height), fill=(*primary, 255))
            draw.rectangle((safe.left, split + round(height * 0.035), safe.left + bar[0],
                            split + round(height * 0.035) + bar[1]), fill=(*accent, 255))
            block.draw(draw, safe.left, split + round(height * 0.06), text_width, ink)
            logo_position = (width - safe.right - logo.width, split + round(height * 0.025)) if logo else None
    else:  # panel
        ink = (255, 255, 255) if dark else (20, 24, 30)
        logo = _logo(logos, dark, logo_box)
        block = _block(draw, card, fonts, text_width, size, scale=scale, head_lines=lines, uppercase=caps(False))
        margin, gap = safe.left, round(height * 0.012)
        header = max(logo.height if logo else 0, 8)
        top = height - (margin // 2 + header + gap * 2 + block.height(draw) + margin + safe.bottom - margin)
        draw.rectangle((0, top, width, height), fill=(*primary, alpha(232)))
        bar_y = top + margin // 2 + header // 2 - bar[1] // 2
        draw.rectangle((margin, bar_y, margin + bar[0], bar_y + bar[1]), fill=(*accent, 255))
        block.draw(draw, margin, top + margin // 2 + header + gap * 2, text_width, ink)
        logo_position = (width - safe.right - logo.width, top + margin // 2) if logo else None

    if card.counter:
        x, y = width - safe.right - counter_box[2] - 24, safe.top
        draw.rounded_rectangle((x, y, x + counter_box[2] + 24, y + counter_box[3] + 16), radius=12,
                               fill=(*primary, 220))
        draw.text((x + 12, y + 4), card.counter, font=counter_font, fill=(255, 255, 255) if dark else (20, 24, 30))
    if logo and logo_position:
        overlay.alpha_composite(logo, (round(logo_position[0]), round(logo_position[1])))
    return overlay


@dataclass(frozen=True)
class Assets:
    """Wszystko, czego grafika potrzebuje od marki poza tekstem."""

    fonts: dict[str, Path | None]
    logos: dict[str, Path | None]
    layout: str
    tuning: Tuning


def _brand_assets(session: Session, data_dir: Path, brand: Brand) -> Assets:
    kit = branding.kit_of(session, brand.id)
    fonts = {role: branding.font_path(data_dir, kit, role) for role in branding.FONT_ROLES}
    logos = {kind: branding.logo_path(data_dir, brand.id, kind) for kind in ("main", "dark")}
    return Assets(fonts, logos, kit.graphic_layout, branding.tuning_of(kit))


def _compose(background: bytes, size: tuple[int, int], card: Card, brand: Brand, assets: Assets) -> bytes:
    return compose(background, size, card, brand, assets.fonts, assets.logos, assets.layout, assets.tuning)


def recompose(session: Session, data_dir: Path, item: ProductionItem) -> None:
    """Nakłada aktualny tekst na istniejące tła (bez kosztów). Grafiki nadmiarowych slajdów znikają."""
    images = [image for image in images_of(session, item.id) if image.background]
    if not images:
        return
    brand = session.get(Brand, item.brand_id)
    assets = _brand_assets(session, data_dir, brand)
    cards = cards_of(item)
    base = folder(data_dir, item)
    for image in images:
        if image.index >= len(cards):
            _remove(base, image)
            session.delete(image)
            continue
        background = (base / image.background).read_bytes()
        (base / image.image).write_bytes(_compose(background, target_size(item.format, item.platform),
                                                  cards[image.index], brand, assets))
        if image.motion:  # animacja ma stary tekst lub układ; klip żywego tła zostaje do ponownej animacji
            (base / image.motion).unlink(missing_ok=True)
            image.motion, image.motion_status = "", ""
        image.updated_at = now()
        session.add(image)
    session.commit()


def _remove(base: Path, image: ProductionImage) -> None:
    for name in (image.background, image.image, image.motion, image.motion_clip):
        if name:
            (base / name).unlink(missing_ok=True)


def remove_all(session: Session, data_dir: Path, item: ProductionItem) -> None:
    for image in images_of(session, item.id):
        session.delete(image)
    shutil.rmtree(folder(data_dir, item), ignore_errors=True)


# --- generowanie ---------------------------------------------------------------------------------------------


def art_prompt(item: ProductionItem, cards: list[Card], brand: Brand, layout: str = DEFAULT_LAYOUT,
               style: str = "", keep: str = "") -> str:
    """style: styl obrazów, które projekt już ma. Nowe obrazy mają do nich pasować.
    keep: opis zdjęć do zachowania."""
    colors = ", ".join(f"{name} {value}" for name, value in brand.colors.items())
    slides = "\n".join(f"{i}. {card.headline} – {card.body}".strip(" –") or f"{i}. (zdjęcie bez tekstu)"
                       for i, card in enumerate(cards, 1))
    same = f" Seria ma już styl, przepisz go bez zmian: {style}" if style else ""
    return f"""Przygotuj opisy obrazów do wygenerowania, po jednym na każdą grafikę ({len(cards)}), po angielsku.
Materiał: {item.title}. Hak: {item.content.get('hook', '')}
Teksty grafik (nakłada je Studio, NIE umieszczaj ich na obrazie):
{slides}
Wskazówki realizacyjne: {item.content.get('notes', '')}
Kolory marki: {colors or 'brak'}.

{direction.text(item)}

style: wspólny styl serii po angielsku, wynikający z pomysłu: technika i narzędzie, światło, paleta nazwana słowami, faktura
i poziom wykończenia. Do 50 słów. Kolory marki niesie już warstwa z tekstem i logo, więc nie
muszą być w kadrze.{same}

{keep}

visual, po jednym na grafikę, po angielsku. Tylko to, co widać, bez powtarzania stylu. Długość i kolejność wynikają z pomysłu:
pusty kadr wystarczy opisać dwoma zdaniami, a gęsty wymaga 150 słów. Zacznij od tego, co w obrazie najważniejsze, i opisz to
tak, żeby dwóch ilustratorów narysowało to samo: rodzaj, materiał, liczba, skala, układ i skąd patrzymy. Resztę dodaj tylko
wtedy, gdy zmienia obraz. Bez cudzych logo.
Studio położy na obrazie tekst, więc: {LAYOUTS.get(layout, LAYOUTS[DEFAULT_LAYOUT]).calm_area}.
Pierwszy obraz zatrzymuje przewijanie. Kolejne prowadzą pomysł: mogą się zmieniać co slajd albo celowo powtarzać ten sam kadr
z jedną różnicą. Obraz dopowiada tekst zamiast go ilustrować słowo w słowo. Zakaz napisów, logo, osób publicznych i twarzy dzieci dopisuje Studio.

{PICTURE}"""


def start(context: JobContext, item_id: int, only_missing: bool, image_id: int | None = None,
          prompt: str = "", own: bool = False, quality: str = "medium") -> None:
    """Grafiki w tle: wszystkie brakujące albo jedna wskazana do ponownego wygenerowania; prompt to gotowy opis
    tła (np. z oceny wizualnej) zamiast nowego opisu od Grafika. own: opis człowieka, do którego nie dopisujemy
    stylu serii."""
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
    launch(context, _generate, item_id, ids, prompt, own, quality)


def _generate(context: JobContext, item_id: int, image_ids: list[int], prompt: str, own: bool, quality: str) -> None:
    with Session(context.engine) as session, context.http() as http:
        item = session.get(ProductionItem, item_id)
        brand = session.get(Brand, item.brand_id)
        images = [session.get(ProductionImage, image_id) for image_id in image_ids]
        cards = cards_of(item)
        link = f"/marka/{brand.id}/produkcja?widok=projekty&projekt={item.id}"
        failed = 0
        try:
            style = _series_style(session, item_id, skip=[] if prompt else image_ids)
            if prompt:
                visuals = [prompt if own else visual_prompts.in_style(prompt, style)] * len(cards)
            else:
                designer, _ = llm.brain_for(session, context.box, http, brand.id, "graphic_designer")
                visuals = _art_direction(session, context.data_dir, brand, item, cards, designer, style)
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
        assets = _brand_assets(session, context.data_dir, brand)
        style_images = branding.style_references(context.data_dir, brand.id)
        kept = subjects.photos(context.data_dir, subjects.chosen(session, item), subjects.GENERATOR_SIDE)
        calm_area = LAYOUTS[assets.layout if assets.layout in LAYOUTS else DEFAULT_LAYOUT].calm_area
        base = folder(context.data_dir, item)
        base.mkdir(parents=True, exist_ok=True)
        size = target_size(item.format, item.platform)
        for image in images:
            image.prompt = visuals[image.index] if image.index < len(visuals) else visuals[-1]
            try:
                costs.ensure_budget(session, brand.id)
                card = cards[image.index]
                background, completion = painter.image(
                    visual_prompts.image(image.prompt, size, calm_area if card.headline or card.body else "",
                                         faithful=bool(kept)),
                    "1536x1024" if size[0] > size[1] else "1024x1536", quality,
                    references=visual_prompts.References(
                        kept, _same_shoot(session, base, image) if kept else [], style_images))
                usage.record(session, brand.id, "graphic_designer", "production_image", completion)
                _remove(base, image)
                stamp = now().strftime("%Y%m%d%H%M%S")
                image.background = f"tlo-{image.index + 1}-{stamp}.png"
                image.image = f"grafika-{image.index + 1}-{stamp}.png"
                (base / image.background).write_bytes(background)
                (base / image.image).write_bytes(_compose(background, size, card, brand, assets))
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


def _series_style(session: Session, item_id: int, skip: list[int]) -> str:
    """Styl gotowych obrazów projektu, żeby nowy pasował do reszty. skip: obrazy, które powstają od nowa."""
    done = (image for image in images_of(session, item_id) if image.background and image.id not in skip)
    return next((style for image in done if (style := visual_prompts.split(image.prompt)[1])), "")


def _same_shoot(session: Session, base: Path, image: ProductionImage) -> list[bytes]:
    """Gotowy obraz z tej samej serii: przy zdjęciach do zachowania kolejne kadry powstają w tym samym miejscu i świetle."""
    done = (other for other in images_of(session, image.item_id) if other.id != image.id and other.status == "done")
    return [(base / other.background).read_bytes() for other in done][:1]


def _art_direction(session: Session, data_dir: Path, brand: Brand, item: ProductionItem, cards: list[Card],
                   designer: Brain, style: str) -> list[str]:
    direction.of(session, brand, item, "graphic_designer", designer)
    system = system_prompt(session, brand, "graphic_designer")
    kept = subjects.chosen(session, item)
    keep = subjects.brief(kept)
    try:
        layout = branding.kit_of(session, brand.id).graphic_layout
        form, completion = designer.structured(system, art_prompt(item, cards, brand, layout, style, keep), "zapisz_obrazy",
                                             "Zapisuje opisy obrazów do wygenerowania.", ART_SCHEMA,
                                             ArtForm.model_validate,
                                             images=subjects.photos(data_dir, kept, subjects.READER_SIDE))
    except StructuredError as error:
        usage.record(session, brand.id, "graphic_designer", "production_art", error.completion)
        raise
    usage.record(session, brand.id, "graphic_designer", "production_art", completion)
    series = style or form.style
    shots = [prompt_check.Shot(visual.visual) for visual in form.images[:len(cards)]]
    space = LAYOUTS.get(layout, LAYOUTS[DEFAULT_LAYOUT]).calm_area
    shots = prompt_check.improve(session, brand, "graphic_designer", designer, f"{direction.text(item)}\n\n{keep}", series, shots,
                                 [card.headline for card in cards[:len(shots)]], space)
    return [visual_prompts.described(shot.visual, series) for shot in shots]


PREVIEW_CARD = Card("3 błędy, przez które espresso jest kwaśne", "Za grubo zmielona kawa, za zimna woda i za krótki "
                    "czas parzenia.", "1/5")


def layout_preview(session: Session, data_dir: Path, brand: Brand, layout: str) -> bytes:
    """Podgląd układu grafiki fontem, kolorami i logo marki na neutralnym tle."""
    if layout not in LAYOUTS:
        raise ValueError(layout)
    return _sample(brand, _brand_assets(session, data_dir, brand), PREVIEW_CARD, (150, 120, 95))


def style_preview(brand: Brand, fonts: dict[str, Path | None], layout: str, headline: str,
                  logos: dict[str, Path | io.BytesIO] | None = None) -> bytes:
    """Podgląd stylu, zanim marka powstanie: prawdziwy układ, fonty i kolory na tle w kolorze marki."""
    assets = Assets(fonts, logos or {}, layout, DEFAULT_TUNING)
    tint = "secondary" if layout == "statement" else "accent"  # „Hasło” barwi cały obraz: akcent zmieniłby kolor marki
    return _sample(brand, assets, Card(headline, ""), rgb(brand.colors[tint]))


def _sample(brand: Brand, assets: Assets, card: Card, tint: tuple[int, int, int]) -> bytes:
    size = (1080, 1350)
    backdrop = Image.blend(Image.new("RGB", size, tint), Image.linear_gradient("L").resize(size).convert("RGB"), 0.45)
    buffer = io.BytesIO()
    backdrop.save(buffer, "PNG")
    picture = Image.open(io.BytesIO(_compose(buffer.getvalue(), size, card, brand, assets)))
    picture.thumbnail((540, 675))
    output = io.BytesIO()
    picture.save(output, "PNG")
    return output.getvalue()


# --- animacja ------------------------------------------------------------------------------------------------


LIVE_PROMPT = ("Subtle, slow, natural motion of this exact scene: {visual} Only light, air, fabric, steam or water move, "
               "in a gentle loop. Locked-off static camera. Keep the composition, subject, light and colors of the first "
               "frame. No new objects, no text, no logos.")


def _live_body(image: ProductionImage, frame_url: str) -> dict:
    return {"image_url": frame_url, "prompt": LIVE_PROMPT.format(visual=visual_prompts.split(image.prompt)[0] or "the scene."),
            "duration": motion.LIVE_SECONDS, "sound": "off"}


def live_quote(context: JobContext, item_id: int, image_id: int) -> float | None:
    """Cena żywego tła od Higgsfield (zapytanie o cenę nic nie kosztuje); None, gdy Higgsfield jej nie podał."""
    with Session(context.engine) as session, context.http() as http:
        item, image = _animatable(session, context, item_id, image_id, paid=True)
        clips = HiggsfieldClient(connected_secret(session, context.box, "higgsfield"), http)
        model = IMAGE_TO_VIDEO[_video_quality(session, item.brand_id)]
        try:
            price, _ = clips.estimate(model, _live_body(image, "https://example.com/tlo.png"))
        except AIError as error:
            raise JobError(str(error)) from error
        return price or None


def _video_quality(session: Session, brand_id: str) -> str:
    settings = session.get(ProductionSettings, brand_id)
    return settings.video_quality if settings else "std"


def _animatable(session: Session, context: JobContext, item_id: int, image_id: int,
                paid: bool) -> tuple[ProductionItem, ProductionImage]:
    item = session.get(ProductionItem, item_id)
    image = session.get(ProductionImage, image_id)
    if image is None or image.item_id != item_id or image.status != "done":
        raise JobError("Najpierw przygotuj tę grafikę.")
    if image.motion_status == "generating":
        raise JobError("Animacja tej grafiki już powstaje.")
    if paid:
        if connected_secret(session, context.box, "higgsfield") is None:
            raise JobError("Podłącz Higgsfield w Integracjach, żeby ożywić tło grafiki.")
        costs.ensure_budget(session, item.brand_id)
    return item, image


def animate(context: JobContext, item_id: int, image_id: int, live: bool = False, new_clip: bool = False) -> None:
    """Animacja w tle. live: żywe tło; zapisany klip służy bez kosztów, nowy powstaje z new_clip albo gdy go
    jeszcze nie ma."""
    with Session(context.engine) as session:
        current = session.get(ProductionImage, image_id)
        paid = live and (new_clip or not (current and current.motion_clip))
        _, image = _animatable(session, context, item_id, image_id, paid)
        image.motion_status, image.motion_error, image.updated_at = "generating", "", now()
        session.add(image)
        session.commit()
    launch(context, _animate, item_id, image_id, live, paid)


def _animate(context: JobContext, item_id: int, image_id: int, live: bool, paid: bool) -> None:
    with Session(context.engine) as session, context.http() as http:
        item = session.get(ProductionItem, item_id)
        image = session.get(ProductionImage, image_id)
        brand = session.get(Brand, item.brand_id)
        base = folder(context.data_dir, item)
        stamp = now().strftime("%Y%m%d%H%M%S")
        try:
            if paid:
                clip = _live_clip(session, context, http, item, image, base, stamp)
                if image.motion_clip:
                    (base / image.motion_clip).unlink(missing_ok=True)
                image.motion_clip = clip
            size = target_size(item.format, item.platform)
            assets = _brand_assets(session, context.data_dir, brand)
            work = base / f"animacja-{image.index + 1}"
            work.mkdir(parents=True, exist_ok=True)
            cover((base / image.background).read_bytes(), size).convert("RGB").save(work / "tlo.png")
            layer(size, cards_of(item)[image.index], brand, assets.fonts, assets.logos, assets.layout,
                  assets.tuning).save(work / "warstwa.png")
            style = motion.tune(motion.MOTION_STYLES.get(branding.kit_of(session, brand.id).motion_style,
                                                         motion.MOTION_STYLES[motion.DEFAULT_MOTION]), assets.tuning)
            name = f"ruch-{image.index + 1}-{stamp}.mp4"
            clip_path = base / image.motion_clip if live and image.motion_clip else None
            motion.render(work / "tlo.png", clip_path, work / "warstwa.png", size, style, base / name,
                          motion.LIVE_SECONDS if clip_path else motion.DURATION)
            shutil.rmtree(work, ignore_errors=True)
            if image.motion:
                (base / image.motion).unlink(missing_ok=True)
            image.motion, image.motion_status, image.motion_error = name, "done", ""
        except (AIError, MontageError, costs.BudgetExceeded) as error:
            details = getattr(error, "diagnostics", "")
            if details:
                diagnostics.save(context.log_dir, "animacja", details)
            image.motion_status, image.motion_error = "failed", str(error)
        image.updated_at = now()
        session.add(image)
        session.commit()


def _live_clip(session: Session, context: JobContext, http, item: ProductionItem, image: ProductionImage,
               base: Path, stamp: str) -> str:
    """Tło grafiki ożywione przez Kling; zwraca nazwę zapisanego klipu."""
    costs.ensure_budget(session, item.brand_id)
    clips = HiggsfieldClient(connected_secret(session, context.box, "higgsfield"), http)
    model = IMAGE_TO_VIDEO[_video_quality(session, item.brand_id)]
    frame_url = clips.upload((base / image.background).read_bytes(), "image/png")
    body = _live_body(image, frame_url)
    price, answer = clips.estimate(model, body)
    if price <= 0:
        diagnostics.save(context.log_dir, "wycena-higgsfield", f"model: {model}\nodpowiedź /estimate: {answer}")
    url = clips.generate(model, body, idempotency_key=f"studio-grafika-{image.id}-{stamp}")
    name = f"zywe-tlo-{image.index + 1}-{stamp}.mp4"
    (base / name).write_bytes(clips.download(url))
    usage.record_usd(session, item.brand_id, "higgsfield", "image_motion", price, model=model)
    return name
