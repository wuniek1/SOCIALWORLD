"""Prompty dla generatorów obrazu i wideo: po angielsku, w budowie zalecanej przez dostawców modeli.

Obraz (OpenAI): przeznaczenie, scena, styl, kompozycja i ograniczenia w osobnych częściach. Agent opisuje scenę i styl,
a to, co wynika z formatu i układu marki, dopisuje Studio, więc żaden obraz nie powstaje bez tych zasad.
Wideo (Kling): kadr początkowy jest już obrazem, więc prompt opisuje tylko ruch; bez kadru opisuje też scenę.
"""

STYLE_MARK = "\nStyle: "
CLEAN = "No text, letters, numbers, logos or watermarks anywhere, including on objects. "
PEOPLE = "No recognizable public figures and no children's faces. Natural hands and faces, no extra limbs."
RATIOS = {(1080, 1350): "4:5 portrait", (1080, 1920): "9:16 portrait", (1280, 720): "16:9 landscape",
          (1920, 1080): "16:9 landscape"}


def described(scene: str, style: str) -> str:
    """Opis obrazu, który widać w projekcie i który ocena wizualna może poprawić: scena i styl serii."""
    return f"{scene.strip()}{STYLE_MARK}{style.strip()}" if style.strip() else scene.strip()


def split(description: str) -> tuple[str, str]:
    scene, _, style = description.partition(STYLE_MARK)
    return scene, style


def in_style(description: str, style: str) -> str:
    """Poprawiony opis bez własnego stylu dostaje styl serii."""
    return described(description, "" if STYLE_MARK in description else style)


def image(description: str, size: tuple[int, int], calm_area: str = "") -> str:
    """Tło grafiki. calm_area: gdzie Studio położy tekst."""
    space = f"\n- Leave room for a headline added later: {calm_area}." if calm_area else ""
    return f"""Background picture for a social media post, without any lettering.

Scene: {description}

Composition:
- The picture will be cropped to {RATIOS[size]}: keep the subject away from the edges.{space}

Constraints: {CLEAN}{PEOPLE}"""


def first_frame(description: str, size: tuple[int, int]) -> str:
    return f"""First frame of a video shot, caught a moment before the action continues.

Scene: {description}

Composition:
- The picture will be cropped to {RATIOS[size]}: keep the subject away from the edges.
- Captions are added later: keep the top quarter and the middle of the lower half free of key details.

Constraints: {CLEAN}{PEOPLE}"""


def clip(description: str, motion: str, framed: bool) -> str:
    """Ruch ujęcia. Bez opisu ruchu (plany sprzed 0.43.0, poprawione ujęcie) model prowadzi scenę sam."""
    keep = "Keep the subject, setting, light and colors of the first frame." if framed else ""
    scene = "" if framed and motion else description
    return " ".join(part for part in (scene, motion, keep, "One continuous shot, no cuts, no text or logos.") if part)
