"""Zdjęcia do zachowania: produkt, osoba albo miejsce, które mają wyglądać w projekcie tak jak naprawdę.

To co innego niż wzorce stylu z Brandingu: z tamtych generator bierze smak, a stąd sam obiekt. Zdjęcia wybiera człowiek
z Materiałów marki. Ogląda je agent, który pisze opisy, generator obrazów i kontrola gotowego materiału.
"""

import io
from collections.abc import Sequence
from pathlib import Path

from PIL import Image, ImageOps
from sqlmodel import Session

from studio.models import MediaAsset, ProductionItem
from studio.services import media

MAX_SUBJECTS = 4
GENERATOR_SIDE, READER_SIDE = 1536, 1024  # generator potrzebuje drobnych detali, agentowi wystarcza mniejszy obraz


class SubjectError(ValueError):
    """Tych zdjęć nie da się wybrać; komunikat jest dla użytkownika."""


def chosen(session: Session, item: ProductionItem) -> list[MediaAsset]:
    """Wybrane zdjęcia, które nadal są w Materiałach."""
    found = (session.get(MediaAsset, asset_id) for asset_id in item.subjects or [])
    return [asset for asset in found if asset and asset.brand_id == item.brand_id and asset.kind == "image"]


def choose(session: Session, item: ProductionItem, asset_ids: list[int]) -> None:
    item.subjects = list(dict.fromkeys(asset_ids))
    if len(item.subjects) > MAX_SUBJECTS:
        raise SubjectError(f"Wybierz najwyżej {MAX_SUBJECTS} zdjęcia.")
    if len(chosen(session, item)) != len(item.subjects):
        raise SubjectError("Wybierz zdjęcia z Materiałów tej marki.")
    session.add(item)
    session.commit()


def photos(data_dir: Path, assets: Sequence[MediaAsset], side: int) -> list[bytes]:
    return [_jpeg(media.path_of(data_dir, asset), side) for asset in assets]


def _jpeg(path: Path, side: int) -> bytes:
    """Zdjęcie obrócone tak, jak je widać w telefonie, bez metadanych (także miejsca), z wycinkiem na białym tle."""
    with Image.open(path) as image:
        picture = ImageOps.exif_transpose(image).convert("RGBA")
    picture.thumbnail((side, side))
    flat = Image.new("RGB", picture.size, "white")
    flat.paste(picture, mask=picture)
    buffer = io.BytesIO()
    flat.save(buffer, "JPEG", quality=92)
    return buffer.getvalue()


def brief(assets: Sequence[MediaAsset]) -> str:
    """Część polecenia dla agenta, który opisuje obrazy do tych zdjęć."""
    if not assets:
        return ""
    listing = "\n".join(f"{number}. {asset.description or asset.filename}" for number, asset in enumerate(assets, 1))
    return f"""Zdjęcia do zachowania, dołączone do polecenia:
{listing}
Generator dostanie te same zdjęcia. To, co na nich jest, ma w gotowym obrazie zostać sobą.
- Gdy obraz to pokazuje, napisz w visual „from the reference photos” i wymień cechy, po których widać podmianę: liczbę
  elementów, kształt, materiał, kolor, oznaczenia, a u osoby twarz, włosy i sylwetkę. Tylko to, co naprawdę widzisz.
- Zdjęcie może pokazywać część całości, na przykład sam detal. Resztę zbuduj opisem.
- Miejsce, światło i kadr opisz tak dokładnie, jakby zdjęć nie było. Tła ze zdjęć nie przenoś.
- Jeśli pomysł nie wymaga inaczej, obrazy wyglądają jak jedna sesja: to samo miejsce, pora i światło, a zmieniają się
  odległość i kąt."""
