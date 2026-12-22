import io

import pytest
from PIL import Image

from studio.catalog.fonts import font_file
from studio.services import logo_art
from studio.services.logo_art import Design, LogoArtError

COLORS = {"primary": "#1F4D3A", "secondary": "#FBF3E4", "accent": "#F2A33A"}
FONT = font_file("Fraunces", "heading")
CUP = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" fill="rgb(254,254,254)"/>
<script>alert(1)</script><image href="https://example.com/x.png"/><g transform="translate(10 10)" onclick="x()">
<path style="fill:#20503b" d="M0 0h80v40H0z"/><path fill="#fff" d="M20 10h20v20H20z"/><circle cx="60" cy="20" r="8" fill="#F0A038"/></g></svg>"""


def test_mark_keeps_only_shapes_in_brand_roles():
    mark = logo_art.clean(CUP, COLORS)
    assert not any(word in mark for word in ("script", "image", "onclick", "href", "rect"))  # tło też znika
    assert all(role in mark for role in (logo_art.PRIMARY, logo_art.ACCENT, logo_art.PAPER))


def test_white_cutout_becomes_transparent_and_each_version_gets_its_colors():
    mark = logo_art.clean(CUP, COLORS)
    drawing, paints = logo_art._parsed(mark), logo_art.paints(COLORS)
    for kind, color in (("main", (0x1F, 0x4D, 0x3A)), ("dark", (0xFB, 0xF3, 0xE4))):
        picture = logo_art.picture(drawing, paints[kind], 800)
        assert picture.size == (800, 400)
        assert picture.getpixel((50, 50)) == (*color, 255)
        assert picture.getpixel((600, 200)) == (0xF2, 0xA3, 0x3A, 255)
        assert picture.getpixel((300, 200))[3] == 0


@pytest.mark.parametrize("svg", ["to nie svg", "<svg/>", '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"/>',
                                 '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 nan 9"><path d="M0 0h9v9z"/></svg>',
                                 '<!DOCTYPE svg [<!ENTITY a "b">]><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"/>'])
def test_unusable_drawing_is_refused(svg):
    with pytest.raises(LogoArtError):
        logo_art.clean(svg, COLORS)


@pytest.mark.parametrize("layout", logo_art.LAYOUTS)
def test_lockup_fits_mark_and_name_with_polish_letters(layout):
    mark = logo_art.clean(CUP, COLORS)
    logo = logo_art.lockup("Żółta Gęś", FONT, Design(mark), layout)
    picture = logo_art.picture(logo, logo_art.paints(COLORS)["main"], 900)
    left, top, right, bottom = picture.getchannel("A").getbbox()
    assert left <= 2 and top <= 2 and right >= picture.width - 2 and bottom >= picture.height - 2
    assert "<text" not in logo.svg() and logo_art.PRIMARY not in logo.svg(logo_art.paints(COLORS)["main"])


def test_traced_image_keeps_sharp_corners():
    drawn = logo_art.clean('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><path fill="#1F4D3A" d="M10 10h80v80H10z"/>'
                           '<path fill="#F2A33A" d="M40 40h20v20H40z"/></svg>', COLORS)
    paint = logo_art.paints(COLORS)["main"]
    image = Image.new("RGB", (1024, 1024), "white")
    symbol = logo_art.mark_picture(drawn, paint, 800)
    image.paste(symbol, (112, 112), symbol)
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    traced = logo_art.mark_picture(logo_art.trace(buffer.getvalue(), COLORS), paint, 800)
    assert traced.getpixel((4, 4)) == traced.getpixel((795, 795)) == (0x1F, 0x4D, 0x3A, 255)
    assert traced.getpixel((304, 304)) == (0xF2, 0xA3, 0x3A, 255) and traced.getpixel((292, 400)) == (0x1F, 0x4D, 0x3A, 255)


def test_reworked_letter_replaces_the_original_and_stays_in_line():
    letters, _ = logo_art.lettering("Dom", FONT)
    added = logo_art.clean('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -900 900 900">'
                           '<path fill="#1F4D3A" d="M0 -700h500v700H0z"/></svg>', COLORS)
    name = logo_art.reworked("Dom", FONT, [1], added)
    logo = logo_art.lockup("Dom", FONT, Design("", name), "above")
    assert logo.shapes.count("<path") == 3 and "M0 -700h500v700H0z" in logo.shapes
    assert logo.box[0] + logo.box[2] == pytest.approx(letters.box[0] + letters.box[2])  # reszta liter na swoich miejscach


def test_stem_is_a_plausible_share_of_the_capital():
    assert 0.1 < logo_art.stem(FONT) < 0.4


def test_icon_is_square_and_survives_a_round_avatar():
    picture = logo_art.picture(logo_art.icon("Kawa", FONT, logo_art.clean(CUP, COLORS)), logo_art.paints(COLORS)["icon"], 400)
    left, top, right, bottom = picture.getchannel("A").getbbox()
    assert picture.size == (400, 400)
    assert max((x - 200) ** 2 + (y - 200) ** 2 for x in (left, right) for y in (top, bottom)) <= 200 ** 2
