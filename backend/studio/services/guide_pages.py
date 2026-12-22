"""Co jest w materiałach marki, odczytane na tym komputerze i bez kosztów: strony PDF, teksty, kolory, fonty i logo.

Wszystko jest tylko danymi. SVG przed narysowaniem traci skrypty i odnośniki, a PDF rysujemy bez uruchamiania skryptów.
"""

import io
import math
import re
import threading
import zipfile
from collections import Counter
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from xml.etree import ElementTree

import pypdfium2 as pdfium
import resvg_py
from PIL import Image, ImageChops, ImageFont, UnidentifiedImageError
from pypdfium2 import raw as pdfium_raw

from studio.services.guide_intake import MaterialError

Box = tuple[float, float, float, float]  # lewy, górny, prawy, dolny brzeg jako część strony (0–1)

PDF_LOCK = threading.Lock()  # biblioteka PDFium nie jest bezpieczna dla wielu wątków naraz
MAX_PAGES = 400
PAGE_SIDE = 1400
PATCH = 28  # Claude liczy obraz w polach 28 × 28 pikseli; do MAX_PATCHES nie zmniejsza go, więc współrzędne się zgadzają
MAX_PATCHES = 1500
LOGO_SIDE = 1600
MAX_RATIO = 25
DRAWING_CHARS = 60
MAX_XML = 40 * 1024 * 1024
FONT_PAGES = 40
SVG_FORBIDDEN = {"script", "foreignObject", "iframe", "audio", "video", "animate", "animateMotion", "animateTransform",
                 "set"}
ENTITY = re.compile(r"<!ENTITY\s+([\w.:-]+)\s+(?:\"([^\"&<%]{0,200})\"|'([^'&<%]{0,200})')\s*>")
OUTSIDE_URL = re.compile(r"url\(\s*['\"]?(?!\s*#)[^)]*\)|@import[^;]*;?", re.I)
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


# --- PDF -----------------------------------------------------------------------------------------------------


@contextmanager
def _document(path: Path):
    with PDF_LOCK:
        try:
            document = pdfium.PdfDocument(path)
        except pdfium.PdfiumError as error:
            locked = "password" in str(error).casefold()
            raise MaterialError("plik jest zabezpieczony hasłem" if locked else "nie da się otworzyć tego PDF") from error
        try:
            yield document
        except pdfium.PdfiumError as error:
            raise MaterialError("nie da się odczytać tego PDF") from error
        finally:
            document.close()


def read_pdf(path: Path) -> dict:
    """Tekst każdej strony, wymiary, fonty osadzone w pliku i czy to pojedynczy rysunek (np. logo zapisane jako PDF)."""
    texts, sizes, fonts, photo = [], [], Counter(), False
    with _document(path) as document:
        pages = len(document)
        for index in range(min(pages, MAX_PAGES)):
            page = document[index]
            text = page.get_textpage().get_text_bounded()
            texts.append(re.sub(r"[ \t]+", " ", text.replace("\r\n", "\n").replace("\ufffe", "-")).strip())
            sizes.append(list(page.get_size()))
            if index < FONT_PAGES:
                kinds = [pdfium_raw.FPDF_PAGEOBJ_TEXT, pdfium_raw.FPDF_PAGEOBJ_IMAGE]
                for item in page.get_objects(filter=kinds, max_depth=4):
                    if item.type == pdfium_raw.FPDF_PAGEOBJ_TEXT:
                        fonts[_font_label(item.get_font().get_base_name())] += 1
                    elif pages == 1:
                        left, bottom, right, top = item.get_bounds()
                        photo = photo or (right - left) * (top - bottom) > 0.5 * sizes[0][0] * sizes[0][1]
    drawing = pages == 1 and not photo and len(texts[0]) < DRAWING_CHARS
    return {"pages": pages, "texts": texts, "sizes": sizes, "drawing": drawing,
            "fonts": [name for name, _ in fonts.most_common(12) if name]}


def _font_label(name: str) -> str:
    return re.sub(r"^[A-Z]{6}\+", "", name)


def page_size(width: float, height: float) -> tuple[int, int]:
    """Największy obraz strony, którego model nie zmniejszy."""
    side = PAGE_SIDE
    while True:
        scale = side / max(width, height)
        size = max(1, round(width * scale)), max(1, round(height * scale))
        if patches(*size) <= MAX_PATCHES:
            return size
        side -= 20


def patches(width: int, height: int) -> int:
    return math.ceil(width / PATCH) * math.ceil(height / PATCH)


def page_image(path: Path, page: int) -> Image.Image:
    with _document(path) as document:
        sheet = document[page - 1]
        width, height = sheet.get_size()
        target = page_size(width, height)
        return sheet.render(scale=target[0] / width).to_pil().convert("RGB").resize(target)


def _page_area(path: Path, page: int, box: Box, side: int) -> Image.Image:
    with _document(path) as document:
        sheet = document[page - 1]
        width, height = sheet.get_size()
        left, top, right, bottom = box
        crop = (left * width, (1 - bottom) * height, (1 - right) * width, top * height)
        scale = side / max((right - left) * width, (bottom - top) * height)
        return sheet.render(scale=scale, crop=crop).to_pil().convert("RGB")


# --- teksty --------------------------------------------------------------------------------------------------


def read_text(path: Path) -> list[str]:
    """Tekst dokumentu; prezentacja PPTX daje osobny tekst dla każdego slajdu."""
    if path.suffix not in {".docx", ".pptx"}:
        content = path.read_bytes()[:MAX_XML]
        if content.startswith((b"\xff\xfe", b"\xfe\xff")):
            return [content.decode("utf-16", "replace").strip()]
        try:
            return [content.decode("utf-8-sig").strip()]
        except UnicodeDecodeError:
            return [content.decode("cp1250", "replace").strip()]
    try:
        with zipfile.ZipFile(path) as archive:
            if path.suffix == ".docx":
                return [_paragraphs(archive, "word/document.xml")]
            slides = [name for name in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)]
            return [_paragraphs(archive, name) for name in sorted(slides, key=lambda name: int(re.sub(r"\D", "", name)))]
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, RuntimeError) as error:
        raise MaterialError("nie da się odczytać tego dokumentu") from error


def _paragraphs(archive: zipfile.ZipFile, name: str) -> str:
    with archive.open(name) as entry:
        content = entry.read(MAX_XML + 1)
    if len(content) > MAX_XML or b"<!DOCTYPE" in content:
        raise MaterialError("dokument jest za duży albo ma niedozwolone elementy")
    lines = []
    for paragraph in ElementTree.fromstring(content).iter():
        if _local(paragraph.tag) == "p":
            lines.append("".join(node.text or "" for node in paragraph.iter() if _local(node.tag) == "t").strip())
    return "\n".join(line for line in lines if line)


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


# --- SVG, obrazy i fonty -------------------------------------------------------------------------------------


def safe_svg(content: bytes) -> str:
    """SVG bez skryptów, animacji, odnośników i plików z zewnątrz. Proste encje z Illustratora wpisujemy na miejsce."""
    text = content.decode("utf-8-sig", "replace")
    if "<!DOCTYPE" in text:
        start = text.index("<!DOCTYPE")
        opened, closed = text.find("[", start), text.find(">", start)
        end = text.find("]>", start) + 2 if 0 <= opened < closed else closed + 1
        if end < start + 2:
            raise MaterialError("plik SVG jest uszkodzony")
        entities = {name: double or single for name, double, single in ENTITY.findall(text[start:end])[:40]}
        text = text[:start] + text[end:]
        for name, value in entities.items():
            text = text.replace(f"&{name};", value)
    if "<!DOCTYPE" in text or "<!ENTITY" in text or len(text) > MAX_XML:
        raise MaterialError("plik SVG ma niedozwolone elementy")
    try:
        root = ElementTree.fromstring(text.strip())
    except (ElementTree.ParseError, ValueError) as error:
        raise MaterialError("plik SVG jest uszkodzony") from error
    for parent in list(root.iter()):
        for child in list(parent):
            if _local(child.tag) in SVG_FORBIDDEN or not isinstance(child.tag, str):
                parent.remove(child)
        if _local(parent.tag) == "style":
            parent.text = OUTSIDE_URL.sub("", parent.text or "")
        for name, value in list(parent.attrib.items()):
            local = _local(name)
            outside = local == "href" and not value.strip().startswith(("#", "data:image/png", "data:image/jpeg"))
            if outside or local.lower().startswith("on"):
                del parent.attrib[name]
            else:
                parent.attrib[name] = OUTSIDE_URL.sub("none", value)
    return ElementTree.tostring(root, encoding="unicode")


def svg_colors(svg: str) -> list[str]:
    return [color for color, _ in Counter(value.upper() for value in HEX.findall(svg)).most_common(16)]


def picture(path: Path, kind: str) -> Image.Image:
    """Obraz, SVG albo rysunek z PDF jako RGBA; przezroczyste tło zostaje, puste marginesy znikają."""
    if kind == "pdf":
        with _document(path) as document:
            sheet = document[0]
            scale = LOGO_SIDE / max(sheet.get_size())
            image = sheet.render(scale=scale, fill_color=(0, 0, 0, 0)).to_pil().convert("RGBA")
    else:
        try:
            source = io.BytesIO(_drawn_svg(path)) if kind == "svg" else path
            with Image.open(source) as opened:
                opened.load()
                image = opened.convert("RGBA")
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
            raise MaterialError("nie da się otworzyć tego obrazu") from error
    filled = image.getchannel("A").getbbox()
    if not filled:
        raise MaterialError("obraz jest pusty")
    image = image.crop(filled)
    if max(image.size) > MAX_RATIO * min(image.size):
        raise MaterialError("obraz ma nietypowe proporcje")
    image.thumbnail((LOGO_SIDE, LOGO_SIDE))
    return image


def _drawn_svg(path: Path) -> bytes:
    svg = safe_svg(path.read_bytes())
    root = ElementTree.fromstring(svg)
    view = [float(value) for value in re.findall(r"-?[\d.]+(?:e-?\d+)?", root.get("viewBox", ""))]
    width, height = view[2:4] if len(view) == 4 else (_length(root.get("width")), _length(root.get("height")))
    if not (width > 0 and height > 0) or max(width, height) > MAX_RATIO * min(width, height):
        raise MaterialError("plik SVG nie ma poprawnych wymiarów")
    size = {"width": LOGO_SIDE} if width >= height else {"height": LOGO_SIDE}
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, **size))


def _length(value: str | None) -> float:
    found = re.match(r"[\d.]+", value or "")
    return float(found.group()) if found else 0


def on_background(image: Image.Image) -> Image.Image:
    """Przezroczysty obraz na tle, na którym go widać: jasny na ciemnym, ciemny na jasnym."""
    backdrop = Image.new("RGB", image.size, "#2B2B2B" if is_light(image) else "#FFFFFF")
    backdrop.paste(image, mask=image.getchannel("A"))
    return backdrop


def is_transparent(image: Image.Image) -> bool:
    return image.getchannel("A").getextrema()[0] < 40


def is_light(image: Image.Image) -> bool:
    """Czy przezroczysty obraz jest jasny, czyli przeznaczony na ciemne tło."""
    small = image.resize((64, 64))
    pixels = [value for value, alpha in zip(small.convert("L").tobytes(), small.getchannel("A").tobytes(), strict=True) if alpha > 128]
    return is_transparent(image) and bool(pixels) and sum(pixels) / len(pixels) > 200


def font_name(path: Path) -> tuple[str, str]:
    """Rodzina i odmiana zapisane w pliku fontu."""
    try:
        family, style = ImageFont.truetype(io.BytesIO(path.read_bytes()), 20).getname()
    except (OSError, ValueError) as error:
        raise MaterialError("nie da się otworzyć tego fontu") from error
    return (family or path.stem)[:60], (style or "Regular")[:40]


# --- kolory i logo na stronie --------------------------------------------------------------------------------


def nearest_color(image: Image.Image, wanted: tuple[int, int, int], reach: int = 36) -> tuple[int, int, int] | None:
    """Kolor, który naprawdę jest na obrazie, najbliżej odczytanego przez model. None, gdy nic podobnego tam nie ma."""
    small = image.copy()
    small.thumbnail((500, 500), Image.Resampling.NEAREST)
    colors = small.getcolors(small.width * small.height) or []
    needed = small.width * small.height * 0.0008
    close = [(max(abs(a - b) for a, b in zip(color, wanted, strict=True)), -count, color)
             for count, color in colors if count >= needed]
    best = min(close, default=None)
    return best[2] if best and best[0] <= reach else None


def cut_logo(path: Path, page: int, box: Box) -> tuple[Image.Image, bool]:
    """Logo wycięte ze strony PDF. Ramkę od modelu poszerzamy, dopóki znak jej dotyka, a jednolite tło usuwamy.

    Zwraca obraz i informację, czy tło udało się usunąć."""
    return _cut(lambda area, side: _page_area(path, page, area, side), box)


def without_white(image: Image.Image) -> Image.Image:
    """Logo na białym prostokącie (np. JPG) traci tło. Inne jednolite tło zostaje, bo bywa częścią znaku."""
    flat = image.convert("RGB")
    background, share = _border_color(flat)
    if is_transparent(image) or share < 0.95 or min(background) < 245:
        return image
    return cut_picture(image, (0, 0, 1, 1))[0]


def cut_picture(image: Image.Image, box: Box) -> tuple[Image.Image, bool]:
    """To samo z obrazu, np. arkusza z kilkoma wersjami logo."""
    def area(part: Box, _side: int) -> Image.Image:
        left, top, right, bottom = part
        return image.convert("RGB").crop((round(left * image.width), round(top * image.height),
                                          max(round(right * image.width), round(left * image.width) + 1),
                                          max(round(bottom * image.height), round(top * image.height) + 1)))
    return _cut(area, box)


def _cut(render: Callable[[Box, int], Image.Image], box: Box) -> tuple[Image.Image, bool]:
    step_x, step_y = (box[2] - box[0]) * 0.03, (box[3] - box[1]) * 0.05
    box = _within((box[0] - step_x, box[1] - step_y, box[2] + step_x, box[3] + step_y))
    for _ in range(8):
        sample = render(box, 500)
        background, share = _border_color(sample)
        if share < 0.6:
            return render(box, LOGO_SIDE).convert("RGBA"), False  # zdjęcie albo gradient: tła nie zgadujemy
        filled = _ink(sample, background).point(lambda value: 255 * (value > 60)).getbbox()
        if not filled:
            break
        grown = _within((box[0] - step_x * (filled[0] <= 1), box[1] - step_y * (filled[1] <= 1),
                         box[2] + step_x * (filled[2] >= sample.width - 1), box[3] + step_y * (filled[3] >= sample.height - 1)))
        if grown == box:
            break
        box = grown
    image = render(box, LOGO_SIDE)
    ink = _ink(image, _border_color(image)[0])
    filled = ink.point(lambda value: 255 * (value > 60)).getbbox()
    if not filled:
        raise MaterialError("w tym miejscu strony nie ma logo")
    result = image.convert("RGBA")
    result.putalpha(ink)
    return result.crop(filled), True


def _within(box: Box) -> Box:
    return max(box[0], 0.0), max(box[1], 0.0), min(box[2], 1.0), min(box[3], 1.0)


def _border_color(image: Image.Image) -> tuple[tuple[int, int, int], float]:
    """Najczęstszy kolor brzegu i jaka część brzegu go ma."""
    width, height = image.size
    edges = [(0, 0, width, 1), (0, height - 1, width, height), (0, 0, 1, height), (width - 1, 0, width, height)]
    colors: Counter = Counter()
    for edge in edges:
        colors.update({color: count for count, color in image.crop(edge).getcolors(2 * (width + height))})
    main, _ = colors.most_common(1)[0]
    near = sum(count for color, count in colors.items() if max(abs(a - b) for a, b in zip(main, color, strict=True)) <= 10)
    return main, near / colors.total()


def _ink(image: Image.Image, background: tuple[int, int, int]) -> Image.Image:
    """Przezroczystość: tło znika, wygładzone krawędzie są półprzezroczyste, a reszta zostaje kryjąca."""
    red, green, blue = ImageChops.difference(image, Image.new("RGB", image.size, background)).split()
    return ImageChops.lighter(ImageChops.lighter(red, green), blue).point(lambda value: 0 if value < 8 else min(255, value * 5))
