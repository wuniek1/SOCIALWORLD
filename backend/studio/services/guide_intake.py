"""Materiały nowej marki: bezpieczne przyjęcie plików i paczek ZIP z brand guide'em.

Pliki są z zewnątrz, więc nic z nich nie decyduje o tym, co i gdzie zapisujemy: nazwy na dysku nadaje Studio, rodzaj
sprawdzamy po zawartości, a rozmiar liczymy w trakcie rozpakowywania, bez wiary w nagłówek ZIP.
"""

import hashlib
import unicodedata
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import BinaryIO

KINDS = {
    "pdf": {".pdf", ".ai"},  # plik Illustratora ma zwykle w środku PDF
    "image": {".png", ".jpg", ".jpeg", ".webp", ".gif", ".tif", ".tiff"},
    "svg": {".svg"},
    "font": {".ttf", ".otf"},
    "text": {".txt", ".md", ".docx", ".pptx"},
}
MB = 1024 * 1024
MAX_SIZE = {"pdf": 300 * MB, "image": 60 * MB, "svg": 5 * MB, "font": 10 * MB, "text": 60 * MB}
MAX_TOTAL = 1024 * MB  # razem po rozpakowaniu
MAX_FILES = 300
MAX_ENTRIES = 10_000
MAX_NESTED = 300 * MB
MAX_NOTES = 20
CHUNK = MB
STUDIO_COPY = "brand.json"


class MaterialError(ValueError):
    """Materiałów nie da się przyjąć; komunikat jest dla użytkownika."""


@dataclass
class Intake:
    """Przyjęte pliki i powody, dla których resztę pominięto."""

    folder: Path
    files: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    skipped: Counter = field(default_factory=Counter)
    seen: set[str] = field(default_factory=set)
    total: int = 0

    def note(self, name: str, problem: str) -> None:
        if len(self.notes) < MAX_NOTES:
            self.notes.append(f"{name}: {problem}.")

    def summary(self) -> list[str]:
        """Uwagi razem z jednym zdaniem o plikach, których Studio nie czyta."""
        if not self.skipped:
            return self.notes
        kinds = ", ".join(f"{suffix} ({count})" for suffix, count in self.skipped.most_common(12))
        return [*self.notes, f"Nie czytamy plików: {kinds}. Jeśli jest w nich coś ważnego, zapisz to jako PDF, PNG albo SVG."]


def receive(folder: Path, uploads: Iterable[tuple[str, BinaryIO]]) -> Intake:
    folder.mkdir(parents=True, exist_ok=True)
    intake = Intake(folder)
    for name, source in uploads:
        _accept(intake, clean_name(name), source, depth=0)
    if not intake.files:
        raise MaterialError(" ".join(["Nie ma tu pliku, który umiemy odczytać. Dodaj PDF, obrazy, SVG, fonty TTF lub OTF "
                                      "albo dokumenty TXT, MD, DOCX, PPTX.", *intake.summary()]))
    return intake


def clean_name(name: str) -> str:
    """Nazwa tylko do pokazania na ekranie: foldery zostają, znaki sterujące i wyjścia poza folder nie."""
    text = unicodedata.normalize("NFC", name.replace("\\", "/"))
    text = "".join(char for char in text if char.isprintable())
    parts = [part.strip() for part in text.split("/") if part.strip() not in {"", ".", ".."}]
    return "/".join(parts)[-200:] or "plik"


def _accept(intake: Intake, name: str, source: BinaryIO, depth: int) -> None:
    path = PurePosixPath(name)
    suffix = path.suffix.lower()
    if any(part.startswith((".", "__MACOSX")) for part in path.parts) or path.name in {"Thumbs.db", "desktop.ini"}:
        return
    if suffix == ".zip":
        _unpack(intake, name, source, depth)
        return
    kind = next((kind for kind, suffixes in KINDS.items() if suffix in suffixes), None)
    if kind is None:
        intake.skipped[suffix or "bez rozszerzenia"] += 1
        return
    if len(intake.files) >= MAX_FILES:
        raise MaterialError(f"To za dużo plików. Zostaw najwyżej {MAX_FILES}: brand guide, logo, fonty i opisy.")
    number = len(intake.files) + 1
    target = intake.folder / f"{number}{suffix}"
    problem, digest = _write(intake, target, source, MAX_SIZE[kind])
    problem = problem or ("" if _matches(suffix, target) else "zawartość nie pasuje do rozszerzenia")
    if problem or digest in intake.seen:
        target.unlink(missing_ok=True)
        if problem:
            intake.note(name, problem)
        return
    intake.seen.add(digest)
    intake.files.append({"id": number, "name": name, "kind": kind, "stored": target.name, "size": target.stat().st_size})


def _write(intake: Intake, target: Path, source: BinaryIO, limit: int) -> tuple[str, str]:
    """Zapis z liczeniem bajtów: za duży plik pomijamy, a za duża całość przerywa przyjmowanie. Zwraca problem i skrót."""
    digest, size = hashlib.sha256(), 0
    with target.open("wb") as out:
        while chunk := source.read(CHUNK):
            size += len(chunk)
            intake.total += len(chunk)
            if intake.total > MAX_TOTAL:
                raise MaterialError("Materiały mają po rozpakowaniu ponad 1 GB. Zostaw brand guide, logo, fonty i opisy.")
            if size > limit:
                return f"plik jest za duży, limit to {limit // MB} MB", ""
            digest.update(chunk)
            out.write(chunk)
    return "" if size else "plik jest pusty", digest.hexdigest()


def _matches(suffix: str, path: Path) -> bool:
    with path.open("rb") as content:
        head = content.read(2048)
    if suffix in KINDS["pdf"]:
        return b"%PDF" in head[:1024]
    if suffix in KINDS["font"]:
        return head[:4] in {b"\x00\x01\x00\x00", b"true", b"OTTO"}
    if suffix in {".docx", ".pptx"}:
        return head.startswith(b"PK\x03\x04")
    if suffix in {".txt", ".md"}:
        return head.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" not in head
    return True  # obrazy sprawdza Pillow, a SVG parser


def _entry_name(info: zipfile.ZipInfo) -> str:
    """Polskie znaki w nazwach: ZIP bez znacznika UTF-8 Python czyta jako cp437, a to zwykle UTF-8 (Mac) albo cp852."""
    if info.flag_bits & 0x800:
        return clean_name(info.filename)
    raw = info.filename.encode("cp437", "replace")
    for encoding in ("utf-8", "cp852"):
        try:
            return clean_name(raw.decode(encoding))
        except UnicodeDecodeError:
            continue
    return clean_name(info.filename)


def _unpack(intake: Intake, name: str, source: BinaryIO, depth: int) -> None:
    """Paczka i paczki w niej (jeden poziom w głąb). Wpisy czytamy strumieniem, nigdy nie zapisujemy pod ich ścieżką."""
    if depth > 1:
        intake.note(name, "paczka w paczce w paczce, rozpakuj ją i dodaj pliki osobno")
    elif depth:
        inner = intake.folder / "paczka.zip"
        problem, _ = _write(intake, inner, source, MAX_NESTED)
        if problem:
            intake.note(name, problem)
        else:
            with inner.open("rb") as content:
                _entries(intake, name, content, depth)
        inner.unlink()
    else:
        _entries(intake, name, source, depth)


def _entries(intake: Intake, name: str, content: BinaryIO, depth: int) -> None:
    try:
        with zipfile.ZipFile(content) as archive:
            entries = [info for info in archive.infolist() if not info.is_dir()]
            if len(entries) > MAX_ENTRIES:
                raise MaterialError(f"W paczce „{name}” jest ponad {MAX_ENTRIES} plików. Zostaw brand guide, logo, fonty i opisy.")
            if any(info.filename == STUDIO_COPY for info in entries):
                raise MaterialError("To kopia marki z DËNËGA. Wgraj ją w części „Z pliku DËNËGA”, wtedy wróci w całości i bez kosztów.")
            for info in entries:
                inner = _entry_name(info)
                try:
                    with archive.open(info) as entry:
                        _accept(intake, inner, entry, depth + 1)
                except (RuntimeError, NotImplementedError, zipfile.BadZipFile, zlib.error, EOFError):
                    intake.note(inner, "plik w paczce jest zaszyfrowany albo uszkodzony")
    except zipfile.BadZipFile as error:
        if depth:
            intake.note(name, "paczka jest uszkodzona")
        else:
            raise MaterialError(f"Pliku „{name}” nie da się otworzyć jako ZIP. Spakuj materiały jeszcze raz.") from error
