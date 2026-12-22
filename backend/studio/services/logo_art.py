"""Logo jako wektor: czyste SVG znaku, złożenie z nazwą i trzy wersje do Brandingu.

Znak trzymamy w trzech rolach zamiast kolorów: główny, akcent i tło. Każdą rolę zapisuje jeden kanał RGB, więc
po narysowaniu piksel mówi, ile w nim której roli. Dzięki temu ten sam znak dostaje kolory każdej wersji, a białe
wycięcia zamieniają się w przezroczystość, także na wygładzonych krawędziach.
"""

import io
import math
import re
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree
from xml.sax.saxutils import quoteattr

import resvg_py
import uharfbuzz as hb
import vtracer
from PIL import Image, ImageChops, ImageColor, ImageFilter, ImageStat

from studio.services.colors import INK, WHITE, contrast, rgb

PRIMARY, ACCENT, PAPER = "#ff0000", "#00ff00", "#0000ff"
LAYOUTS = {"beside": "Znak obok nazwy", "above": "Znak nad nazwą"}
MAX_SVG = 400_000  # znaków
MARK_SIDE = 1000
TRACE_SIDE = 1536
ENLARGE = 3
EDGE = 5  # grubość krawędzi w pikselach
MAX_MISS = 0.02  # tyle powierzchni znaku może odbiegać od płaskich kolorów
SVG_NS = "http://www.w3.org/2000/svg"
GEOMETRY = {
    "g": (), "path": ("d",), "rect": ("x", "y", "width", "height", "rx", "ry"), "circle": ("cx", "cy", "r"),
    "ellipse": ("cx", "cy", "rx", "ry"), "polygon": ("points",), "polyline": ("points",), "line": ("x1", "y1", "x2", "y2"),
}
SHARED = ("transform", "fill-rule", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-miterlimit")
BACKGROUND = re.compile(rf'<(\w+)[^>]* fill="{PAPER}" stroke="none"></\1>')  # pod znakiem, więc niewidoczne
SAFE_VALUE = re.compile(r"^[\w\s.,()+%-]*$")


class LogoArtError(ValueError):
    """Rysunek nie nadaje się na znak; komunikat jest dla użytkownika."""


@dataclass(frozen=True)
class Drawing:
    """Kształty SVG w kolorach ról i pole, które zajmują."""

    shapes: str
    box: tuple[float, float, float, float]

    def svg(self, paint: dict[str, str] | None = None) -> str:
        shapes = self.shapes
        for role, color in (paint or {}).items():
            shapes = shapes.replace(role, color)
        x, y, width, height = self.box
        return f'<svg xmlns="{SVG_NS}" viewBox="{x:g} {y:g} {width:g} {height:g}">{shapes}</svg>'


# --- znak od modelu ------------------------------------------------------------------------------------------


def clean(svg: str, colors: dict[str, str]) -> str:
    """Znak z odpowiedzi modelu: tylko kształty (bez skryptów, odnośników, obrazów i tekstu), w kolorach ról."""
    if len(svg) > MAX_SVG or "<!" in re.sub(r"<!--.*?-->|<!DOCTYPE svg[^\[>]*>", "", svg, flags=re.S):
        raise LogoArtError("Rysunek jest za duży albo zawiera niedozwolone elementy.")
    try:
        root = ElementTree.fromstring(svg.strip())
    except ElementTree.ParseError as error:
        raise LogoArtError("Rysunek nie jest poprawnym plikiem SVG.") from error
    roles = {PRIMARY: colors.get("primary") or INK, ACCENT: colors.get("accent") or INK, PAPER: WHITE}
    shapes = _shapes(root, roles, {"fill": "#000000", "stroke": "none"})
    first_ink = min((at for role in (PRIMARY, ACCENT) if (at := shapes.find(role)) >= 0), default=0)
    before, painted = shapes[:first_ink], shapes[first_ink:]
    drawing = Drawing(BACKGROUND.sub("", before) + painted, _view_box(root))
    return _trimmed(drawing).svg()


def trace(image: bytes, colors: dict[str, str]) -> str:
    """Znak z obrazu: kolory sprowadzone do ról, a kształty obrysowane krzywymi. Obraz, który nie jest płaski
    (cienie, gradienty, faktura), odrzucamy, bo wektor byłby tylko jego przybliżeniem."""
    try:
        with Image.open(io.BytesIO(image)) as source:
            drawn = source.convert("RGBA")
    except OSError as error:
        raise LogoArtError("Nie udało się odczytać obrazu znaku.") from error
    drawn.thumbnail((TRACE_SIDE, TRACE_SIDE))
    flat = Image.new("RGB", drawn.size, WHITE)
    flat.paste(drawn, mask=drawn)
    palette = Image.new("P", (1, 1))
    roles = [rgb(WHITE), rgb(colors.get("primary", "")), rgb(colors.get("accent") or colors.get("primary", ""))]
    palette.putpalette([value for color in roles for value in color])
    # Filtr usuwa cienkie obwódki: na krawędzi bieli z ciemnym kolorem piksele pośrednie bywają bliższe akcentowi.
    mapped = flat.quantize(palette=palette, dither=Image.Dither.NONE).filter(ImageFilter.ModeFilter(EDGE))
    miss = ImageChops.difference(flat, mapped.convert("RGB")).convert("L").point(lambda value: 255 * (value > 48))
    ink = mapped.point(lambda index: 255 * (index > 0), "L")
    # Same krawędzie nie liczą się jako błąd: po zwężeniu znika z nich wszystko, co ma parę pikseli grubości.
    if ImageStat.Stat(miss.filter(ImageFilter.MinFilter(EDGE))).sum[0] > MAX_MISS * ImageStat.Stat(ink).sum[0]:
        raise LogoArtError("Ten znak wyszedł z cieniami albo gradientem, więc nie da się go czysto zamienić na wektor.")
    smooth = _areas(flat, mapped, roles)
    config = vtracer.Config(filter_speckle=8 * ENLARGE, corner_threshold=70, length_threshold=8.0, splice_threshold=60,
                            path_precision=0, simplify=1.0)
    return clean(config.convert_pixels(smooth.tobytes(), *smooth.size), {"primary": PRIMARY, "accent": ACCENT})


def _areas(flat: Image.Image, mapped: Image.Image, colors: list[tuple[int, int, int]]) -> Image.Image:
    """Pola ról powiększone przed podziałem na kolory: wygładzona krawędź obrazu mówi, gdzie dokładnie biegnie linia,
    więc łuki są równe, a rogi zostają ostre. Piksel wybiera tylko spośród ról, które ma w pobliżu (bez obwódek)."""
    size = (flat.width * ENLARGE, flat.height * ENLARGE)
    large = flat.resize(size, Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(2))
    distances = []
    for index, color in enumerate(colors):
        near = mapped.point(lambda value, wanted=index: 255 * (value == wanted), "L").filter(ImageFilter.MaxFilter(EDGE))
        distance = ImageChops.difference(large, Image.new("RGB", size, color)).convert("L")
        distances.append(ImageChops.lighter(distance, ImageChops.invert(near.resize(size, Image.Resampling.NEAREST))))
    areas = Image.new("RGBA", size, WHITE)
    paper, primary, accent = distances
    for role, own, others in ((PRIMARY, primary, (paper, accent)), (ACCENT, accent, (paper, primary))):
        closer = ImageChops.subtract(ImageChops.darker(*others), own).point(lambda value: 255 * (value > 0))
        areas.paste(role, mask=closer)
    return areas


def _view_box(root: ElementTree.Element) -> tuple[float, float, float, float]:
    try:
        values = root.get("viewBox", "").replace(",", " ").split() or [0, 0, *(
            root.get(side, "").removesuffix("px") for side in ("width", "height"))]
        x, y, width, height = (float(value) for value in values)
    except ValueError as error:
        raise LogoArtError("Rysunek nie ma rozmiaru.") from error
    if not all(map(math.isfinite, (x, y, width, height))) or min(width, height) <= 0:
        raise LogoArtError("Rysunek nie ma rozmiaru.")
    return x, y, width, height


def _shapes(node: ElementTree.Element, roles: dict[str, str], inherited: dict[str, str]) -> str:
    parts = []
    for child in node:
        tag = child.tag.removeprefix(f"{{{SVG_NS}}}") if isinstance(child.tag, str) else ""
        if tag not in GEOMETRY:
            continue
        given = dict(child.attrib)
        for rule in given.pop("style", "").split(";"):
            name, _, value = rule.partition(":")
            given[name.strip()] = value.strip()
        paint = {name: given.get(name) or value for name, value in inherited.items()}
        kept = {name: given[name] for name in (*GEOMETRY[tag], *SHARED) if name in given and SAFE_VALUE.match(given[name])}
        if tag == "g":
            inner = _shapes(child, roles, paint)
        else:
            inner = ""
            kept |= {name: _role(value, roles) for name, value in paint.items()}
        attributes = "".join(f" {name}={quoteattr(value)}" for name, value in kept.items())
        parts.append(f"<{tag}{attributes}>{inner}</{tag}>")
    return "".join(parts)


def _role(color: str, roles: dict[str, str]) -> str:
    """Najbliższa rola: model bywa niedokładny w odcieniach, a znak ma mieć dokładnie kolory marki."""
    if color in {"none", "transparent"}:
        return "none"
    try:
        value = ImageColor.getrgb(color)[:3]
    except ValueError:
        value = rgb(INK)  # np. gradient: logo jest płaskie
    return min(roles, key=lambda role: math.dist(value, rgb(roles[role])))


def _trimmed(drawing: Drawing) -> Drawing:
    """Pole przycięte do samego znaku, bez tła i pustych marginesów."""
    x, y, width, height = drawing.box
    scale = MARK_SIDE / max(width, height)
    ink = _coverage(drawing, round(width * scale))
    bounds = ink.getchannel("A").point(lambda value: 255 * (value > 8)).getbbox()
    if not bounds:
        raise LogoArtError("Rysunek jest pusty.")
    left, top, right, bottom = (value / scale for value in bounds)
    return Drawing(drawing.shapes, (x + left, y + top, right - left, bottom - top))


# --- złożenie z nazwą ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Design:
    """Logo z kreatora: znak i litery. Bez własnych liter nazwę składa font marki."""

    mark: str = ""  # znak, a w logotypie jego litera na awatar
    name: str = ""  # litery w innym kroju albo przerobione
    capital: float = 0  # wysokość wersalika w name; 0 to logotyp, czyli całe logo bez znaku obok

    @property
    def whole(self) -> bool:
        return bool(self.name) and not self.capital


@dataclass(frozen=True)
class Letter:
    char: str
    path: str
    box: tuple[float, float, float, float]  # lewa, górna, prawa, dolna krawędź; linia pisma to y = 0


def _letters(text: str, font_file: Path, tracking: float = 0) -> tuple[list[Letter], float]:
    """Nazwa jako krzywe (plik nie wymaga fontu) i wysokość wersalika. tracking: odstęp w tysięcznych stopnia pisma."""
    face = hb.Face(hb.Blob.from_file_path(str(font_file)))
    font = hb.Font(face)
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(font, buffer)
    commands: list[str] = []
    pen_x = 0.0

    def point(x: float, y: float) -> str:
        return f"{pen_x + x:g} {-y:g}"

    draw = hb.DrawFuncs()
    draw.set_move_to_func(lambda x, y, _: commands.append(f"M{point(x, y)}"))
    draw.set_line_to_func(lambda x, y, _: commands.append(f"L{point(x, y)}"))
    draw.set_quadratic_to_func(lambda a, b, x, y, _: commands.append(f"Q{point(a, b)} {point(x, y)}"))
    draw.set_cubic_to_func(lambda a, b, c, d, x, y, _: commands.append(f"C{point(a, b)} {point(c, d)} {point(x, y)}"))
    draw.set_close_path_func(lambda _: commands.append("Z"))
    letters = []
    for info, position in zip(buffer.glyph_infos, buffer.glyph_positions, strict=True):
        font.draw_glyph(info.codepoint, draw)
        ink = font.get_glyph_extents(info.codepoint)
        if ink and ink.width:
            left = pen_x + ink.x_bearing
            letters.append(Letter(text[info.cluster], "".join(commands),
                                  (left, -ink.y_bearing, left + ink.width, -ink.y_bearing - ink.height)))
        commands.clear()
        pen_x += position.x_advance + tracking * face.upem / 1000
    if not letters:
        raise LogoArtError("Font marki nie ma znaków tej nazwy.")
    capital = font.get_glyph_extents(font.get_nominal_glyph(ord("H")) or buffer.glyph_infos[0].codepoint)
    return letters, abs(capital.height) or letters[0].box[3] - letters[0].box[1]


def _path(letter: Letter) -> str:
    return f'<path d="{letter.path}" fill="{PRIMARY}"/>'


def lettering(text: str, font_file: Path, tracking: float = 0) -> tuple[Drawing, float]:
    """Nazwa złożona fontem i wysokość wersalika."""
    letters, capital = _letters(text, font_file, tracking)
    left, top, right, bottom = (pick(letter.box[side] for letter in letters)
                                for side, pick in enumerate((min, min, max, max)))
    return Drawing("".join(map(_path, letters)), (left, top, right - left, bottom - top)), capital


def letter_sheet(text: str, font_file: Path) -> str:
    """Litery nazwy dla projektanta: numer, pole i krzywe, w układzie, w którym dorysowuje zmiany."""
    letters, _ = _letters(text, font_file)
    return "\n".join(f"{number}. „{letter.char}” pole {' '.join(f'{edge:g}' for edge in letter.box)}: {letter.path}"
                     for number, letter in enumerate(letters, 1))


def reworked(text: str, font_file: Path, hidden: list[int], added: str) -> str:
    """Logotyp: litery fontu bez tych, które zastępuje rysunek (added to wynik clean w układzie liter)."""
    letters, _ = _letters(text, font_file)
    kept = [letter for number, letter in enumerate(letters, 1) if number not in hidden]
    extra = _parsed(added)
    x, y, width, height = extra.box
    boxes = [letter.box for letter in kept] + [(x, y, x + width, y + height)]
    left, top, right, bottom = (pick(box[side] for box in boxes) for side, pick in enumerate((min, min, max, max)))
    return Drawing("".join(map(_path, kept)) + extra.shapes, (left, top, right - left, bottom - top)).svg()


def stem(font_file: Path) -> float:
    """Grubość pionowej kreski litery względem wersalika, żeby znak miał tę samą wagę co nazwa."""
    letters, capital = _letters("l", font_file)
    left, top, right, bottom = letters[0].box
    row = _coverage(Drawing(_path(letters[0]), (left, top, right - left, bottom - top)), 200).getchannel("A")
    middle = row.crop((0, row.height // 2, row.width, row.height // 2 + 1))
    return ImageStat.Stat(middle).mean[0] / 255 * (right - left) / capital


def _placed(shapes: str, box: tuple[float, float, float, float], scale: float, x: float, y: float) -> str:
    return f'<g transform="translate({x:g} {y:g}) scale({scale:g}) translate({-box[0]:g} {-box[1]:g})">{shapes}</g>'


def _parsed(mark: str) -> Drawing:
    """Zapisany znak (wynik clean) z powrotem jako kształty i pole."""
    head, _, rest = mark.partition(">")
    x, y, width, height = (float(value) for value in head.split('viewBox="')[1].rstrip('"').split())
    return Drawing(rest.removesuffix("</svg>"), (x, y, width, height))


def lockup(name: str, font_file: Path, design: Design, layout: str = "beside") -> Drawing:
    """Pełne logo: znak z nazwą. Logotyp i sama nazwa nie mają znaku obok."""
    if design.name:
        letters, capital = _parsed(design.name), design.capital
    else:
        letters, capital = lettering(name, font_file)
    if design.whole or not design.mark:
        return letters
    text, text_box = letters.shapes, letters.box
    symbol = _parsed(design.mark)
    _, _, mark_width, mark_height = symbol.box
    if layout == "above":
        # Znak ma równoważyć nazwę: wysokość z wersalika, ale szeroki znak nie może być szerszy niż nazwa.
        scale = min(capital * 2.6 / mark_height, max(text_box[2], capital * 3) / mark_width)
        width = max(mark_width * scale, text_box[2])
        name_top = mark_height * scale + capital * 0.7
        shapes = (_placed(symbol.shapes, symbol.box, scale, (width - mark_width * scale) / 2, 0)
                  + _placed(text, text_box, 1, (width - text_box[2]) / 2, name_top))
        return Drawing(shapes, (0, 0, width, name_top + text_box[3]))
    scale = capital * 1.9 / mark_height
    height = mark_height * scale
    # Oś znaku trafia w połowę wersalika, a nie w środek pola z ogonkami i kreskami nad literami.
    name_top = height / 2 + capital / 2 + text_box[1]
    name_left = mark_width * scale + capital * 0.55
    shapes = _placed(symbol.shapes, symbol.box, scale, 0, 0) + _placed(text, text_box, 1, name_left, name_top)
    top, bottom = min(0, name_top), max(height, name_top + text_box[3])
    return Drawing(shapes, (0, top, name_left + text_box[2], bottom - top))


def painted(mark: str, colors: dict[str, str]) -> str:
    """SVG znaku w kolorach marki, na przykład do pokazania modelowi."""
    return _parsed(mark).svg({PRIMARY: colors["primary"], ACCENT: colors["accent"], PAPER: WHITE})


def mark_picture(mark: str, paint: dict[str, str], side: int) -> Image.Image:
    drawing = _parsed(mark)
    return picture(drawing, paint, round(side * min(1, drawing.box[2] / drawing.box[3])))


def icon(name: str, font_file: Path, mark: str = "") -> Drawing:
    """Znak (albo pierwsza litera) na środku kwadratu, z marginesem na okrągłe przycięcie awatara."""
    if mark:
        symbol = _parsed(mark)
    else:
        symbol, _ = lettering(name[0].upper(), font_file)
    _, _, width, height = symbol.box
    side = math.hypot(width, height) / 0.8 if mark else height / 0.45
    return Drawing(symbol.shapes, (symbol.box[0] - (side - width) / 2, symbol.box[1] - (side - height) / 2, side, side))


# --- kolory i pliki ------------------------------------------------------------------------------------------


def paints(colors: dict[str, str]) -> dict[str, dict[str, str]]:
    """Kolory ról w każdej wersji. Kolor za mało widoczny na jej tle ustępuje czytelnemu."""
    primary, light = colors.get("primary") or INK, colors.get("secondary") or WHITE
    accent = colors.get("accent") or primary
    light = light if contrast(light, primary) >= 3 else WHITE if contrast(WHITE, primary) >= 3 else INK
    on_white = primary if contrast(primary, WHITE) >= 3 else INK
    on_dark = light if contrast(light, INK) >= 3 else WHITE

    def version(main: str, ground: str) -> dict[str, str]:
        return {PRIMARY: main, ACCENT: accent if contrast(accent, ground) >= 2 else main, PAPER: ground}

    return {"main": version(on_white, WHITE), "dark": version(on_dark, INK), "icon": version(light, primary)}


@dataclass(frozen=True)
class Version:
    """Jedna wersja logo do Brandingu: obraz z przezroczystym tłem i plik SVG do druku."""

    picture: Image.Image
    svg: str


def version(kind: str, name: str, font_file: Path, colors: dict[str, str], design: Design, layout: str,
            width: int) -> Version:
    paint = paints(colors)[kind]
    if kind != "icon":
        drawing = lockup(name, font_file, design, layout)
        return Version(picture(drawing, paint, width), drawing.svg(paint))
    drawing = icon(name, font_file, design.mark)
    x, y, side, _ = drawing.box
    tile = f'<rect x="{x:g}" y="{y:g}" width="{side:g}" height="{side:g}" rx="{side * 0.22:g}" fill="{PRIMARY}"/>'
    # Sam kafelek jest osobną warstwą, bo znak ma na nim wycięcia w jego kolorze.
    result = picture(Drawing(tile, drawing.box), {**paint, PRIMARY: paint[PAPER]}, width)
    result.alpha_composite(picture(drawing, paint, width))
    return Version(result, Drawing(tile.replace(PRIMARY, PAPER) + drawing.shapes, drawing.box).svg(paint))


def _coverage(drawing: Drawing, width: int) -> Image.Image:
    """Narysowane role: kolor piksela to ich proporcja, a przezroczystość pomija tło."""
    try:
        with Image.open(io.BytesIO(resvg_py.svg_to_bytes(svg_string=drawing.svg(), width=max(width, 1),
                                                         skip_system_fonts=True))) as image:
            picture = image.convert("RGBA")
    except (ValueError, OSError) as error:
        raise LogoArtError("Tego rysunku nie da się narysować.") from error
    red, green, blue, alpha = picture.split()
    return Image.merge("RGBA", (red, green, blue, ImageChops.multiply(alpha, ImageChops.invert(blue))))


def picture(drawing: Drawing, paint: dict[str, str], width: int) -> Image.Image:
    """Gotowy obraz z przezroczystym tłem w kolorach wersji."""
    red, green, blue, alpha = _coverage(drawing, width).split()
    # Na krawędzi akcentu z tłem kolor zostaje pełny, a przejście robi sama przezroczystość.
    accented = ImageChops.subtract(green, red).point(lambda value: 255 * (value > 0))
    share = ImageChops.add(green, ImageChops.multiply(blue, accented))
    result = Image.composite(Image.new("RGB", red.size, rgb(paint[ACCENT])), Image.new("RGB", red.size, rgb(paint[PRIMARY])),
                             share).convert("RGBA")
    result.putalpha(alpha)
    return result
