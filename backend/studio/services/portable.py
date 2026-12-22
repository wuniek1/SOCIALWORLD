"""Przenoszenie marki: eksport do pliku ZIP, import z pliku i przeniesienie projektu z innego narzędzia AI.

Jeden format (brand.json) służy wszystkim trzem drogom. Dane spoza Studio przechodzą przez normalize(),
które odrzuca nieznane wartości i zapisuje uwagi zamiast przerywać import. Klucze API nigdy nie trafiają do pliku.
"""

import json
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlmodel import Session, select

from studio import __version__
from studio.catalog.agents import AGENTS, AGENTS_BY_KEY, COLLABORATION, MODEL_CHOICES, OWN_PREFIX, OWN_TASKS
from studio.catalog.design import Tuning
from studio.catalog.fonts import FONTS
from studio.catalog.layouts import LAYOUTS
from studio.catalog.process import FORMATS, LANGUAGES, OTHER_PLATFORM, PLATFORMS, TONES
from studio.catalog.skills import SKILLS, SKILLS_BY_KEY
from studio.catalog.voice import VoiceSettings
from studio.models import (
    AudienceSegment,
    Brand,
    BrandBudget,
    BrandKit,
    BrandSkill,
    Channel,
    DiscoveryProfile,
    MediaAsset,
    MemoryEntry,
    TeamMember,
    TopicSettings,
)
from studio.schemas import COLOR_KEYS, HEX_COLOR
from studio.services import audiences, branding, media, people, samples, skills
from studio.services.ai import first_json
from studio.services.audiences import SegmentIn
from studio.services.channels import add_profile
from studio.services.memory import memory_of, sync_brand_dna
from studio.services.montage import CAPTION_STYLES
from studio.services.motion import MOTION_STYLES
from studio.services.social import ProfileError
from studio.services.team import create_starter_team

FORMAT = "ai-brand-studio/brand"
VERSION = 1
MANIFEST = "brand.json"
MAX_MANIFEST_BYTES = 5 * 1024 * 1024
FILE_PATH = re.compile(r"^(branding|media)/[A-Za-z0-9._-]+$")
OWN_KEY = re.compile(rf"^{OWN_PREFIX}[a-z0-9-]{{1,50}}$")


class PortableError(ValueError):
    """Pliku albo tekstu nie da się wczytać; komunikat jest dla użytkownika."""


class BrandData(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    niche: str = Field(min_length=3, max_length=600)
    audience: str = Field(default="", max_length=300)
    market: str = Field(default="Polska", max_length=80)
    language: str = "pl"
    tone: str = "warm"
    voice_do: str = Field(default="", max_length=1500)
    voice_avoid: str = Field(default="", max_length=1500)
    colors: dict[str, str] = Field(default_factory=dict)
    platforms: list[str] = Field(default_factory=list)
    formats: list[str] = Field(default_factory=list)

    @field_validator("name", "niche", "audience", "market", "voice_do", "voice_avoid", mode="before")
    @classmethod
    def _text(cls, value: Any) -> str:
        if isinstance(value, list):
            value = "\n".join(str(item) for item in value)
        return str(value or "").strip()


class AgentData(BaseModel):
    key: str
    name: str = Field(default="", max_length=60)  # nazwa, zadanie i miejsce w pracy: tylko własny agent marki
    duty: str = Field(default="", max_length=200)
    task: str = ""
    enabled: bool = True
    model: str = "auto"
    collaboration: str = "single"
    skills: list[str] | None = None
    instructions: str | None = Field(default=None, max_length=4000)


class SkillData(BaseModel):
    key: str = Field(default="", max_length=60)
    name: str = Field(default="", max_length=60)
    summary: str = Field(default="", max_length=200)
    instructions: str = Field(min_length=1, max_length=4000)
    custom: bool = False


class MemoryData(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    reason: str = Field(default="", max_length=300)
    kind: str = "rule"
    status: str = "active"
    evidence: int | None = None


class ChannelData(BaseModel):
    platform: str
    role: str = "competitor"
    address: str = Field(min_length=1, max_length=300)
    name: str = Field(default="", max_length=60)  # tylko konta spoza listy serwisów


class TopicsData(BaseModel):
    weekly: bool = True
    weekday: int = Field(default=0, ge=0, le=6)
    time: str = Field(default="07:30", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    focus: str = Field(default="", max_length=300)


class DiscoveryData(BaseModel):
    phrases: list[str] = Field(default_factory=list, max_length=20)
    region: str = "PL"
    language: str = "pl"
    period_days: int = Field(default=30, ge=1, le=365)
    video_format: str = "any"
    min_subscribers: int = Field(default=0, ge=0)
    max_subscribers: int = Field(default=0, ge=0)


class FontsData(BaseModel):
    heading: str = ""
    body: str = ""
    heading_file: str = ""
    body_file: str = ""


class MediaData(BaseModel):
    file: str
    filename: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)


class Manifest(BaseModel):
    format: str = FORMAT
    version: int = VERSION
    app_version: str = ""
    brand: BrandData
    fonts: FontsData = Field(default_factory=FontsData)
    logos: list[str] = Field(default_factory=list)
    style_note: str = Field(default="", max_length=1500)
    caption_style: str = Field(default="highlight", max_length=20)
    graphic_layout: str = Field(default="panel", max_length=20)
    motion_style: str = Field(default="calm", max_length=20)
    tuning: Tuning = Field(default_factory=Tuning)
    voice_settings: VoiceSettings = Field(default_factory=VoiceSettings)
    style_images: list[str] = Field(default_factory=list, max_length=branding.MAX_STYLE_IMAGES)
    skills: list[SkillData] = Field(default_factory=list)
    team: list[AgentData] = Field(default_factory=list)
    memory: list[MemoryData] = Field(default_factory=list)
    channels: list[ChannelData] = Field(default_factory=list)
    topics: TopicsData | None = None
    discovery: DiscoveryData | None = None
    budget_usd: float | None = Field(default=None, ge=0)
    media: list[MediaData] = Field(default_factory=list)
    segments: list[SegmentIn] = Field(default_factory=list, max_length=audiences.MAX_SEGMENTS)


def _agent_name(agent: AgentData) -> str:
    return agent.name or AGENTS_BY_KEY[agent.key].name


def _option(value: str, options) -> str | None:
    """Klucz z katalogu, rozpoznany po kluczu albo po polskiej nazwie."""
    text = str(value).strip().lower()
    for option in options:
        if text in {option.key, option.name.lower()}:
            return option.key
    return None


def normalize(manifest: Manifest) -> tuple[Manifest, list[str]]:
    """Dopasowuje dane do katalogu Studio; wszystko, czego nie da się użyć, opisuje w uwagach."""
    notes: list[str] = []
    brand = manifest.brand
    brand.language = _option(brand.language, LANGUAGES) or "pl"
    tone = _option(brand.tone, TONES)
    if not tone:
        notes.append(f"Ton „{brand.tone}” zamieniony na ciepły. Zmienisz go w edycji marki.")
    brand.tone = tone or "warm"
    brand.colors = {k: v for k, v in brand.colors.items() if k in COLOR_KEYS and HEX_COLOR.match(str(v))}
    for field, options, label in (("platforms", PLATFORMS, "serwis"), ("formats", FORMATS, "format")):
        keys = []
        for value in getattr(brand, field):
            key = _option(value, options)
            if key and key not in keys:
                keys.append(key)
            elif not key:
                notes.append(f"Pominięto nieznany {label}: {value}.")
        setattr(brand, field, keys)

    own_skills: list[SkillData] = []
    for skill in manifest.skills:
        if skill.key in SKILLS_BY_KEY and not skill.custom:
            own_skills.append(skill)
            continue
        if len(skill.name.strip()) < 2:
            notes.append("Pominięto własny skill bez nazwy.")
            continue
        taken = set(SKILLS_BY_KEY) | {item.key for item in own_skills}
        new_key = skill.key if OWN_KEY.match(skill.key) and skill.key not in taken else skills.custom_key(skill.name, taken)
        for agent in manifest.team:
            if agent.skills and skill.key in agent.skills:
                agent.skills = [new_key if key == skill.key else key for key in agent.skills]
        skill.key, skill.custom, skill.name = new_key, True, skill.name.strip()
        own_skills.append(skill)
    manifest.skills = own_skills
    known_skills = set(SKILLS_BY_KEY) | {skill.key for skill in own_skills if skill.custom}

    team = []
    for agent in manifest.team:
        own = agent.key not in AGENTS_BY_KEY
        if own and not (OWN_KEY.match(agent.key) and agent.task in OWN_TASKS and agent.name.strip() and agent.instructions):
            notes.append(f"Pominięto rolę spoza katalogu Studio: {agent.key}.")
            continue
        if any(member.key == agent.key for member in team):
            continue
        if not own:
            agent.name = agent.duty = agent.task = ""
        agent.model = agent.model if agent.model in MODEL_CHOICES else "auto"
        agent.collaboration = agent.collaboration if agent.collaboration in COLLABORATION else "single"
        if agent.skills is not None:
            unknown = [key for key in agent.skills if key not in known_skills]
            if unknown:
                notes.append(f"{_agent_name(agent)}: pominięto nieznane skille {', '.join(unknown)}.")
            agent.skills = [key for key in dict.fromkeys(agent.skills) if key in known_skills]
        agent.instructions = (agent.instructions or "").strip() or None
        team.append(agent)
    manifest.team = team

    memory: dict[str, MemoryData] = {}
    for entry in manifest.memory:
        entry.text = entry.text.strip()
        entry.kind = entry.kind if entry.kind in {"rule", "example", "insight", "way", *samples.KINDS} else "rule"
        entry.status = entry.status if entry.status in {"active", "off"} else "active"
        memory.setdefault(entry.text.lower(), entry)
    manifest.memory = list(memory.values())

    channels = []
    for channel in manifest.channels:
        channel.role = "own" if channel.role == "own" else "competitor"
        if channel.platform == OTHER_PLATFORM and channel.role == "own":
            channels.append(channel)
            continue
        if _option(channel.platform, PLATFORMS) is None:
            notes.append(f"Pominięto profil z nieobsługiwanego serwisu: {channel.platform} {channel.address}.")
            continue
        channel.platform = _option(channel.platform, PLATFORMS)
        channels.append(channel)
    manifest.channels = channels

    if not brand.platforms:
        own = [channel.platform for channel in channels if channel.role == "own" and channel.platform != OTHER_PLATFORM]
        brand.platforms = list(dict.fromkeys(own)) or ["instagram"]
        notes.append("Brak serwisów publikacji: ustawiono " + ", ".join(brand.platforms) + ". Sprawdź w edycji marki.")
    if not brand.formats:
        brand.formats = ["graphics"]
        notes.append("Brak rodzajów treści: ustawiono grafiki. Sprawdź w edycji marki.")

    for role in ("heading", "body"):
        name = getattr(manifest.fonts, role)
        if name and not getattr(manifest.fonts, f"{role}_file") and name not in FONTS:
            notes.append(f"Font „{name}” nie jest na liście Studio. Wgraj jego plik w Brandingu.")
            setattr(manifest.fonts, role, "")
    return manifest, notes


def parse_text(text: str) -> tuple[Manifest, list[str]]:
    """Odpowiedź innego AI: JSON (także w bloku kodu, z tekstem dookoła) w formacie Studio."""
    data = first_json(text or "")
    if data is None:
        raise PortableError("Nie znalazłem danych w formacie Studio. Wklej całą odpowiedź, razem z nawiasami { }.")
    return _manifest(data)


def _manifest(data: dict) -> tuple[Manifest, list[str]]:
    if data.get("format", FORMAT) != FORMAT or int(data.get("version", VERSION)) > VERSION:
        raise PortableError("To nie jest plik marki z aplikacji DËNËGA (dawniej AI Brand Studio) albo pochodzi z nowszej wersji programu.")
    try:
        return normalize(Manifest.model_validate(data))
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(str(p) for p in item['loc'])}: {item['msg']}" for item in error.errors()[:6])
        raise PortableError(f"Dane są niekompletne albo błędne ({problems}). "
                            "Poproś swoje AI o poprawkę i wklej odpowiedź jeszcze raz.") from error


def summary(manifest: Manifest) -> dict:
    """Podgląd przed utworzeniem marki."""
    return {
        "brand": manifest.brand.model_dump(),
        "team": [{"key": a.key, "name": _agent_name(a), "custom_instructions": bool(a.instructions)}
                 for a in manifest.team],
        "skills": [s.name for s in manifest.skills if s.custom],
        "memory": [m.text for m in manifest.memory],
        "channels": [c.model_dump() for c in manifest.channels],
        "fonts": [name for name in (manifest.fonts.heading, manifest.fonts.body) if name],
        "logos": len(manifest.logos),
        "media": len(manifest.media),
    }


# --- eksport -------------------------------------------------------------------------------------------------


def _address(channel: Channel) -> str:
    if channel.platform == "youtube" and channel.external_id.startswith("UC"):
        return f"https://www.youtube.com/channel/{channel.external_id}"
    return channel.handle or channel.external_id


def build_manifest(session: Session, data_dir: Path, brand: Brand, with_media: bool) -> Manifest:
    kit = branding.kit_of(session, brand.id)
    topics = session.get(TopicSettings, brand.id)
    discovery = session.get(DiscoveryProfile, brand.id)
    budget = session.get(BrandBudget, brand.id)
    members = session.exec(select(TeamMember).where(TeamMember.brand_id == brand.id)).all()
    memory = [entry for entry in memory_of(session, brand.id) if entry.source != "brand_dna"]
    channels = session.exec(select(Channel).where(Channel.brand_id == brand.id)).all()
    assets = media.assets_of(session, brand.id) if with_media else []
    brand_skills = session.exec(select(BrandSkill).where(BrandSkill.brand_id == brand.id)).all()
    return Manifest(
        app_version=__version__,
        brand=BrandData.model_validate(brand.model_dump()),
        fonts=FontsData(heading=kit.heading_font, body=kit.body_font,
                        heading_file=f"branding/{kit.heading_file}" if kit.heading_file else "",
                        body_file=f"branding/{kit.body_file}" if kit.body_file else ""),
        logos=[f"branding/logo-{kind}.png" for kind in branding.LOGOS if branding.logo_path(data_dir, brand.id, kind)],
        style_note=kit.style_note,
        caption_style=kit.caption_style,
        graphic_layout=kit.graphic_layout,
        motion_style=kit.motion_style,
        tuning=branding.tuning_of(kit),
        voice_settings=branding.voice_settings_of(kit),
        style_images=[f"branding/{path.name}" for path in branding.style_images(data_dir, brand.id)],
        skills=[SkillData(key=s.key, name=s.name, summary=s.summary, instructions=s.instructions, custom=s.custom)
                for s in brand_skills],
        team=[AgentData(key=m.agent_key, name=m.name, duty=m.duty, task=m.task, enabled=m.enabled, model=m.model, collaboration=m.collaboration,
                        skills=list(m.skills), instructions=m.instructions) for m in members],
        memory=[MemoryData(text=m.text, reason=m.reason or "", kind=m.kind, status=m.status, evidence=m.evidence) for m in memory],
        channels=[ChannelData(platform=c.platform, role=c.role, address=_address(c),
                              name=c.title if c.platform == OTHER_PLATFORM else "") for c in channels],
        topics=TopicsData(weekly=topics.weekly, weekday=topics.weekday, time=topics.time, focus=topics.focus) if topics else None,
        discovery=DiscoveryData.model_validate(discovery.model_dump()) if discovery else None,
        budget_usd=budget.monthly_usd if budget else None,
        media=[MediaData(file=f"media/{a.stored}", filename=a.filename, description=a.description, tags=a.tags)
               for a in assets],
        segments=[SegmentIn.model_validate(s.model_dump())
                  for s in people.segments_of(session, brand.id, include_proposed=False)],
    )


def export_zip(session: Session, data_dir: Path, brand: Brand, with_media: bool) -> Path:
    """Plik ZIP w katalogu tymczasowym; wywołujący usuwa go po wysłaniu."""
    manifest = build_manifest(session, data_dir, brand, with_media)
    handle, name = tempfile.mkstemp(suffix=".zip", dir=data_dir)
    path = Path(name)
    with open(handle, "wb") as raw, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST, manifest.model_dump_json(indent=2))
        folder = branding.folder(data_dir, brand.id)
        for inner in [*manifest.logos, *manifest.style_images, manifest.fonts.heading_file, manifest.fonts.body_file]:
            if inner:
                archive.write(folder / inner.split("/", 1)[1], inner)
        for item in manifest.media:
            archive.write(media.folder(data_dir, brand.id) / item.file.split("/", 1)[1], item.file,
                          compress_type=zipfile.ZIP_STORED)
    return path


# --- import --------------------------------------------------------------------------------------------------


def read_zip(archive: zipfile.ZipFile) -> tuple[Manifest, list[str]]:
    try:
        info = archive.getinfo(MANIFEST)
    except KeyError as error:
        raise PortableError("W pliku ZIP nie ma brand.json. Wybierz plik wyeksportowany z aplikacji DËNËGA.") from error
    if info.file_size > MAX_MANIFEST_BYTES:
        raise PortableError("Plik brand.json jest za duży.")
    try:
        data = json.loads(archive.read(info).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PortableError("Plik brand.json jest uszkodzony.") from error
    if not isinstance(data, dict):
        raise PortableError("Plik brand.json jest uszkodzony.")
    return _manifest(data)


def _entry(archive: zipfile.ZipFile | None, name: str, limit: int):
    """Wpis z archiwum tylko z dozwolonych folderów i w granicy rozmiaru; inaczej None."""
    if archive is None or not FILE_PATH.match(name):
        return None
    try:
        info = archive.getinfo(name)
    except KeyError:
        return None
    return info if info.file_size <= limit else None


def create_brand(session: Session, data_dir: Path, manifest: Manifest,
                 archive: zipfile.ZipFile | None = None, source: str = "import") -> tuple[Brand, list[str]]:
    """Zawsze nowa marka: import niczego nie nadpisuje."""
    notes: list[str] = []
    names = set(session.exec(select(Brand.name)).all())
    name = manifest.brand.name
    if name in names:
        name = f"{name} (import)"[:60]
        notes.append(f"Marka o tej nazwie już istnieje, nowa nazywa się „{name}”.")
    brand = Brand(**{**manifest.brand.model_dump(), "name": name})
    session.add(brand)
    session.flush()

    for skill in manifest.skills:
        session.add(BrandSkill(brand_id=brand.id, key=skill.key, custom=skill.custom, name=skill.name,
                               summary=skill.summary, instructions=skill.instructions))
    if manifest.team:
        for agent in manifest.team:
            defaults = AGENTS_BY_KEY[agent.key].skills if agent.key in AGENTS_BY_KEY else ()
            session.add(TeamMember(
                brand_id=brand.id, agent_key=agent.key, name=agent.name, duty=agent.duty, task=agent.task,
                enabled=agent.enabled, model=agent.model,
                collaboration=agent.collaboration,
                skills=agent.skills if agent.skills is not None else list(defaults),
                instructions=agent.instructions, origin=source))
    else:
        create_starter_team(session, brand)
    sync_brand_dna(session, brand)
    for entry in manifest.memory:
        session.add(MemoryEntry(brand_id=brand.id, kind=entry.kind, text=entry.text, reason=entry.reason, source=source,
                                status=entry.status, evidence=entry.evidence))
    for channel in manifest.channels:
        try:
            add_profile(session, brand, channel.platform, channel.address, channel.role, channel.name)
        except ProfileError as error:
            notes.append(f"Profil {channel.address}: {error}")
    if manifest.topics:
        session.add(TopicSettings(brand_id=brand.id, **manifest.topics.model_dump()))
    if manifest.discovery:
        session.add(DiscoveryProfile(brand_id=brand.id, **manifest.discovery.model_dump()))
    if manifest.budget_usd is not None:
        session.add(BrandBudget(brand_id=brand.id, monthly_usd=manifest.budget_usd))
    for segment in manifest.segments:
        session.add(AudienceSegment(brand_id=brand.id, source=source, **segment.model_dump()))
    kit = BrandKit(brand_id=brand.id, heading_font=manifest.fonts.heading, body_font=manifest.fonts.body,
                   style_note=manifest.style_note,
                   caption_style=manifest.caption_style if manifest.caption_style in CAPTION_STYLES else "highlight",
                   graphic_layout=manifest.graphic_layout if manifest.graphic_layout in LAYOUTS else "panel",
                   motion_style=manifest.motion_style if manifest.motion_style in MOTION_STYLES else "calm",
                   tuning=manifest.tuning.model_dump(), voice_settings=manifest.voice_settings.model_dump())
    session.add(kit)
    session.commit()

    _import_files(session, data_dir, brand, kit, manifest, archive, notes)
    session.refresh(brand)
    return brand, notes


def _import_files(session: Session, data_dir: Path, brand: Brand, kit: BrandKit, manifest: Manifest,
                  archive: zipfile.ZipFile | None, notes: list[str]) -> None:
    for inner in manifest.logos:
        kind = inner.removeprefix("branding/logo-").removesuffix(".png")
        info = _entry(archive, inner, branding.MAX_LOGO_BYTES)
        if info is None or kind not in branding.LOGOS:
            continue
        try:
            branding.save_logo(data_dir, brand.id, kind, archive.read(info))
        except branding.BrandingError as error:
            notes.append(f"{branding.LOGOS[kind]}: {error}")
    for inner in manifest.style_images:
        info = _entry(archive, inner, branding.MAX_LOGO_BYTES)
        if info is None:
            continue
        try:
            branding.save_style_image(data_dir, brand.id, archive.read(info))
        except branding.BrandingError as error:
            notes.append(f"Wzorzec stylu: {error}")
    for role in branding.FONT_ROLES:
        inner = getattr(manifest.fonts, f"{role}_file")
        info = _entry(archive, inner, branding.MAX_FONT_BYTES) if inner else None
        if info is None:
            continue
        try:
            branding.save_font(data_dir, kit, role, getattr(manifest.fonts, role) or "Własny font", archive.read(info))
        except branding.BrandingError as error:
            notes.append(f"Font ({branding.FONT_ROLES[role].lower()}): {error}")
    session.add(kit)
    session.commit()
    for item in manifest.media:
        info = _entry(archive, item.file, media.MAX_BYTES)
        if info is None:
            continue
        try:
            with archive.open(info) as source:
                asset: MediaAsset = media.add(session, data_dir, brand.id, item.filename, source)
        except media.MediaError as error:
            notes.append(str(error))
            continue
        asset.description = item.description[:1000]
        asset.tags = media.clean_tags(item.tags)
        session.add(asset)
        session.commit()


# --- polecenie dla innego AI ---------------------------------------------------------------------------------


def transfer_prompt() -> str:
    """Polecenie do wklejenia w projekcie w ChatGPT, Claude albo innym AI. Odpowiedź wklejasz w Studio."""
    agents = "\n".join(f"- {a.key}: {a.name} – {a.duty}" for a in AGENTS)
    skills = "\n".join(f"- {s.key}: {s.name} – {s.summary}" for s in SKILLS)

    def keys(options) -> str:
        return ", ".join(option.key for option in options)

    template = {
        "format": FORMAT, "version": VERSION,
        "brand": {"name": "", "niche": "", "audience": "", "market": "Polska", "language": "pl", "tone": "warm",
                  "voice_do": "", "voice_avoid": "", "colors": {"primary": "#RRGGBB", "secondary": "#RRGGBB",
                                                                "accent": "#RRGGBB"},
                  "platforms": [], "formats": []},
        "fonts": {"heading": "", "body": ""},
        "skills": [{"key": "wlasny-krotka-nazwa", "name": "", "summary": "", "instructions": ""}],
        "team": [{"key": "", "instructions": "", "skills": []}],
        "memory": [{"text": ""}],
        "channels": [{"platform": "", "role": "own albo competitor", "address": "link do profilu"}],
        "topics": {"focus": ""},
    }
    return f"""Przenoszę ten projekt do aplikacji DËNËGA. Przejrzyj wszystko, co wiesz o tym projekcie:
instrukcje projektu, pliki, wcześniejsze rozmowy, ustalenia o marce, agentach (rolach) i skillach.
Odpowiedz WYŁĄCZNIE jednym blokiem JSON w formacie poniżej, bez komentarzy. Nie wymyślaj niczego, czego nie ustaliliśmy:
puste pola zostaw puste.

Zasady:
- brand.niche: 2–3 zdania o tym, czym zajmuje się marka. brand.voice_do i brand.voice_avoid: każda zasada w nowej linii (\\n).
- brand.language: jedno z: {keys(LANGUAGES)}. brand.tone: jedno z: {keys(TONES)}.
- brand.platforms: z listy: {keys(PLATFORMS)}. brand.formats: z listy: {keys(FORMATS)}.
- team: tylko role z listy poniżej, które pasują do ról z projektu. W „instructions” przepisz ustalone instrukcje tej roli
  (maks. 4000 znaków). „skills”: klucze z listy skilli poniżej.
- skills: WŁASNE skille z projektu (np. pliki SKILL.md, stałe procedury), których nie ma na liście skilli poniżej.
  key zaczyna się od „wlasny-”, instructions to treść skilla (maks. 4000 znaków). Przypisz je rolom w team.skills.
- memory: ważne, trwałe zasady i fakty o marce (np. „Nie pokazujemy twarzy dzieci”), każda jako osobny wpis.
- channels: konta marki (own) i konkurencji (competitor); platform z listy serwisów, address jako link.
- fonts: nazwy fontów marki, jeśli je ustaliliśmy. topics.focus: na jakich tematach marka się skupia.

Role w aplikacji DËNËGA:
{agents}

Skille:
{skills}

Format odpowiedzi:
{json.dumps(template, ensure_ascii=False, indent=2)}
"""
