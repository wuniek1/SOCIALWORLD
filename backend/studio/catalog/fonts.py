"""Fonty do wyboru w brandingu: darmowe (licencja OFL, Google Fonts), także do użytku komercyjnego, z pełnym
zestawem polskich znaków. Pliki są w `assets/fonts`, więc grafiki, napisy i podglądy używają dokładnie tych krojów."""

from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "assets" / "fonts"
FONTS: tuple[str, ...] = (
    "DM Sans", "Inter", "Lato", "Montserrat", "Open Sans", "Poppins", "Roboto", "Source Sans 3", "Work Sans",
    "Manrope", "Nunito", "Space Grotesk", "Oswald", "Bebas Neue", "Playfair Display", "Lora", "Merriweather", "Fraunces",
    "Libre Baskerville",
)


def font_file(name: str, role: str) -> Path | None:
    """Plik fontu z listy: nagłówki pogrubione, tekst zwykły. Kroje z jedną grubością mają tylko plik Regular."""
    if name not in FONTS:
        return None
    stem = name.replace(" ", "")
    bold = FOLDER / f"{stem}-Bold.ttf"
    return bold if role == "heading" and bold.is_file() else FOLDER / f"{stem}-Regular.ttf"
