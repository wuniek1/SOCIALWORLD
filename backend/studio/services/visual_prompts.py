"""Prompty dla generatorów obrazu i wideo: po angielsku, w budowie zalecanej przez dostawców modeli.

Obraz (OpenAI): najpierw scena, potem styl, kadr i ograniczenia w osobnych częściach. Agent opisuje scenę i styl,
a to, co wynika z formatu i układu marki, dopisuje Studio, więc żaden obraz nie powstaje bez tych zasad.
Wideo (Kling): kadr początkowy jest już obrazem, więc prompt opisuje tylko ruch; bez kadru opisuje też scenę.
"""

from dataclasses import dataclass, field

STYLE_MARK = "\nStyle: "
CLEAN = "No text, letters, numbers, logos or watermarks anywhere, including on objects. "
FAITHFUL_CLEAN = ("No added text, letters, numbers, logos or watermarks. Markings that belong to the referenced subject stay "
                  "exactly as in its photos. ")
PEOPLE = "No recognizable public figures and no children's faces. Natural hands and faces, no extra limbs."
RATIOS = {(1080, 1350): "4:5 portrait", (1080, 1920): "9:16 portrait", (1280, 720): "16:9 landscape",
          (1920, 1080): "16:9 landscape"}


@dataclass(frozen=True)
class References:
    """Obrazy dla generatora obok opisu: co zachować, jak wygląda reszta serii i styl marki."""

    subjects: list[bytes] = field(default_factory=list)
    series: list[bytes] = field(default_factory=list)
    style: list[bytes] = field(default_factory=list)
    base: list[bytes] = field(default_factory=list)  # obraz do przerobienia; co zmienić, mówi sam opis

    @property
    def images(self) -> list[bytes]:
        return [*self.base, *self.subjects, *self.series, *self.style]

    def hint(self) -> str:
        """Rola każdego obrazu według kolejności, w jakiej je wysyłamy."""
        roles = (
            (self.subjects, "photos of the real subject. Preserve its identity exactly: shape, proportions, number and "
                            "position of parts, materials, colors and markings; for a person, the face, facial features, "
                            "hair, skin tone and build. Take only the subject from them, not the background, light or "
                            "camera angle. If they show only a part, build the rest from the description. Leave the subject "
                            "out when the description does not mention it."),
            (self.series, "another picture from the same shoot. Keep the same place, time of day, light and color grading, "
                          "unless the description names a different place. Do not repeat its framing."),
            (self.style, "brand style references only. Use them to understand the brand's taste, finish and level of craft. "
                         "Where the description below asks for different light, colors or technique, follow the "
                         "description. Do not copy their subjects, layout, text or logos."))
        lines, first = [], 1 + len(self.base)
        for images, role in roles:
            if images:
                last = first + len(images) - 1
                lines.append(f"{f'Image {first}' if first == last else f'Images {first}-{last}'}: {role}")
                first = last + 1
        return "\n".join(lines) + "\n\n" if lines else ""


def described(scene: str, style: str) -> str:
    """Opis obrazu, który widać w projekcie i który ocena wizualna może poprawić: scena i styl serii."""
    return f"{scene.strip()}{STYLE_MARK}{style.strip()}" if style.strip() else scene.strip()


def split(description: str) -> tuple[str, str]:
    scene, _, style = description.partition(STYLE_MARK)
    return scene, style


def in_style(description: str, style: str) -> str:
    """Poprawiony opis bez własnego stylu dostaje styl serii."""
    return described(description, "" if STYLE_MARK in description else style)


def image(description: str, size: tuple[int, int], calm_area: str = "", faithful: bool = False) -> str:
    """Tło grafiki. calm_area: gdzie Studio położy tekst; faithful: obraz ma zdjęcia do zachowania."""
    space = f"\n- Leave room for a headline added later: {calm_area}." if calm_area else ""
    return f"""{description}

Framing:
- Cropped later to {RATIOS[size]}: keep the subject away from the edges.{space}

Constraints: {FAITHFUL_CLEAN if faithful else CLEAN}{PEOPLE}"""


def first_frame(description: str, size: tuple[int, int], faithful: bool = False) -> str:
    return f"""{description}

Framing:
- First frame of a video shot, a moment before the action continues.
- Cropped later to {RATIOS[size]}: keep the subject away from the edges.
- Captions are added later: keep the top quarter and the middle of the lower half free of key details.

Constraints: {FAITHFUL_CLEAN if faithful else CLEAN}{PEOPLE}"""


def clip(description: str, motion: str, framed: bool, faithful: bool = False) -> str:
    """Ruch ujęcia. Bez opisu ruchu (plany sprzed 0.43.0, poprawione ujęcie) model prowadzi scenę sam."""
    keep = "Keep the subject, setting, light and colors of the first frame." if framed else ""
    if keep and faithful:
        keep += " Its shape, details, markings and any face stay identical through the whole shot."
    scene = "" if framed and motion else description
    return " ".join(part for part in (scene, motion, keep, "One continuous shot, no cuts, no text or logos.") if part)
