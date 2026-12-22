"""Tabele bazy danych. Każda marka ma własny zespół, pamięć i historię zmian."""

from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy import JSON, Column, UniqueConstraint
from sqlmodel import Field, SQLModel


def now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return uuid4().hex


class Brand(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    name: str
    niche: str
    audience: str = ""
    market: str = "Polska"
    language: str = "pl"
    tone: str = "warm"
    voice_do: str = ""
    voice_avoid: str = ""
    colors: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    platforms: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    formats: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class BrandDraft(SQLModel, table=True):
    """Marka w przygotowaniu (First Wave): odpowiedzi, propozycje Załogi, wybór użytkownika i zużycie modeli."""

    id: str = Field(default_factory=new_id, primary_key=True)
    status: str = "working"  # working | ready | failed | created | discarded
    stage: str = ""  # nad czym pracuje Załoga: klucz z first_wave.STAGES
    error: str = ""
    brief: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    research: str = ""
    proposals: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    choice: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    crew: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    usage: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))  # przechodzi na markę
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class BrandGuide(SQLModel, table=True):
    """Materiały nowej marki (brand guide, logo, fonty): wgrane pliki, to, co z nich odczytaliśmy, i wybór użytkownika."""

    id: str = Field(default_factory=new_id, primary_key=True)
    status: str = "working"  # working | new | ready | failed | created | discarded
    stage: str = "check"  # check: darmowe sprawdzenie plików, read: płatny odczyt
    error: str = ""
    files: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    notes: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    findings: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    choice: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    usage: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))  # przechodzi na markę
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class LogoProject(SQLModel, table=True):
    """Kreator logo marki albo szkicu marki: propozycje znaków (SVG w rolach z logo_art) i stan pracy Grafika."""

    id: str = Field(default_factory=new_id, primary_key=True)
    brand_id: str | None = Field(default=None, foreign_key="brand.id", unique=True)
    draft_id: str | None = Field(default=None, foreign_key="branddraft.id", unique=True)
    status: str = "ready"  # working | ready
    error: str = ""
    marks: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    usage: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))  # tylko szkic; przechodzi na markę
    updated_at: datetime = Field(default_factory=now)


class TeamMember(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("brand_id", "agent_key"),)

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    agent_key: str
    name: str = ""  # tylko własny agent marki: nazwa, zadanie i miejsce w pracy (OWN_TASKS)
    duty: str = ""
    task: str = ""
    enabled: bool = True
    model: str = "auto"
    collaboration: str = "single"
    skills: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    instructions: str | None = None
    origin: str = "starter"
    updated_at: datetime = Field(default_factory=now)


class MemoryEntry(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    kind: str  # rule | example | insight (wniosek z wyników) | way (jak marka opowiada) | liked, disliked (wzorce tekstów)
    text: str
    reason: str = ""  # wzorzec tekstu: dlaczego właściciel go lubi albo nie
    source: str
    status: str = "active"  # active | off | proposed (wniosek czeka na decyzję) | rejected
    evidence: int | None = None  # na ilu publikacjach stoi wniosek z wyników
    replaces: int | None = None  # wniosek, który ten nowszy zastąpi po zatwierdzeniu
    created_at: datetime = Field(default_factory=now)


class ChangeLog(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    area: str
    summary: str
    created_at: datetime = Field(default_factory=now)


class Credential(SQLModel, table=True):
    provider: str = Field(primary_key=True)
    secret: str
    status: str = "unchecked"
    message: str = ""
    checked_at: datetime | None = None


class Channel(SQLModel, table=True):
    """Kanał albo profil marki lub konkurencji w jednym serwisie (YouTube, Instagram, TikTok…)."""

    __table_args__ = (UniqueConstraint("brand_id", "platform", "external_id"),)

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    platform: str = "youtube"
    role: str
    external_id: str
    handle: str = ""
    title: str = ""
    thumbnail_url: str = ""
    uploads_playlist: str = ""
    subscribers: int | None = None
    views: int = 0
    video_count: int = 0
    synced_at: datetime | None = None
    error: str = ""
    zernio_id: str = ""  # konto w Zernio, przez które Studio publikuje; puste: publikujesz sam
    zernio_name: str = ""
    created_at: datetime = Field(default_factory=now)


class ChannelSnapshot(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    channel_id: int = Field(foreign_key="channel.id", index=True)
    taken_at: datetime = Field(default_factory=now)
    subscribers: int | None = None
    views: int = 0
    video_count: int = 0


class Video(SQLModel, table=True):
    """Materiał konta w dowolnym serwisie: film, short, rolka, karuzela, zdjęcie albo post."""

    __table_args__ = (UniqueConstraint("channel_id", "external_id"),)

    id: int | None = Field(default=None, primary_key=True)
    channel_id: int = Field(foreign_key="channel.id", index=True)
    external_id: str
    title: str
    published_at: datetime
    duration_s: int = 0
    thumbnail_url: str = ""
    views: int = 0
    likes: int | None = None
    comments: int | None = None
    shares: int | None = None
    url: str = ""
    kind: str = "video"
    views_known: bool = True
    updated_at: datetime = Field(default_factory=now)


class VideoSnapshot(SQLModel, table=True):
    """Kolejne pomiary filmu: z nich liczymy tempo wzrostu."""

    id: int | None = Field(default=None, primary_key=True)
    video_id: int = Field(foreign_key="video.id", index=True)
    taken_at: datetime = Field(default_factory=now)
    views: int = 0
    likes: int | None = None
    comments: int | None = None


class DiscoveryProfile(SQLModel, table=True):
    """Kierunek wyszukiwania konkurencji, zapisany osobno dla każdej marki."""

    brand_id: str = Field(foreign_key="brand.id", primary_key=True)
    phrases: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    region: str = "PL"
    language: str = "pl"
    period_days: int = 30
    video_format: str = "any"
    min_subscribers: int = 0
    max_subscribers: int = 0
    last_run_at: datetime | None = None
    updated_at: datetime = Field(default_factory=now)


class CompetitorCandidate(SQLModel, table=True):
    """Konto znalezione w ostatnim wyszukiwaniu konkurencji, w dowolnym serwisie."""

    __table_args__ = (UniqueConstraint("brand_id", "platform", "external_id"),)

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    platform: str
    external_id: str
    title: str
    handle: str = ""
    url: str = ""
    thumbnail_url: str = ""
    followers: int | None = None
    reach_ratio: float | None = None
    best_content_title: str = ""
    best_content_url: str = ""
    best_content_views: int | None = None
    content_types: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    reason: str = ""
    source: str
    rank: int = 0


class DismissedChannel(SQLModel, table=True):
    """Konto pominięte w wynikach. Klucz ma postać serwis:identyfikator."""

    __table_args__ = (UniqueConstraint("brand_id", "external_id"),)

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    external_id: str
    created_at: datetime = Field(default_factory=now)


class AppliedMigration(SQLModel, table=True):
    id: str = Field(primary_key=True)
    applied_at: datetime = Field(default_factory=now)


class Usage(SQLModel, table=True):
    """Jedno wywołanie modelu AI: kto, czym, ile tokenów i wyszukiwań."""

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    agent_key: str
    provider: str
    model: str
    purpose: str
    input_tokens: int = 0
    output_tokens: int = 0
    web_searches: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    units: int = 0
    usd: float = 0.0
    created_at: datetime = Field(default_factory=now)


class Report(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    kind: str = "analysis"
    title: str
    content: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    pdf_file: str = ""
    status: str = "done"
    error: str = ""
    created_at: datetime = Field(default_factory=now)


class TopicSettings(SQLModel, table=True):
    """Ustawienia cotygodniowego przeglądu tematów marki."""

    brand_id: str = Field(foreign_key="brand.id", primary_key=True)
    weekly: bool = True
    weekday: int = 0  # 0 = poniedziałek
    time: str = "07:30"
    focus: str = ""


class TopicRun(SQLModel, table=True):
    """Jeden przegląd tematów: ręczny albo zaplanowany, z podsumowaniem rynku."""

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    trigger: str = "manual"
    status: str = "running"
    market_summary: str = ""
    notes: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    error: str = ""
    started_at: datetime = Field(default_factory=now)
    finished_at: datetime | None = None


class Topic(SQLModel, table=True):
    """Temat z wynikiem 0–100, źródłami, weryfikacją GPT i pomysłem na materiał."""

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    run_id: int = Field(foreign_key="topicrun.id", index=True)
    title: str
    summary: str
    why_now: str = ""
    category: str = "temat"
    score: int = 0
    score_parts: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    sources: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    idea: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    verification: str = "brak weryfikacji"
    verification_note: str = ""
    status: str = "new"
    created_at: datetime = Field(default_factory=now)


class PriceOverride(SQLModel, table=True):
    """Cena wpisana przez użytkownika w miejsce domyślnej z cennika (USD)."""

    key: str = Field(primary_key=True)
    value: float


class BrandBudget(SQLModel, table=True):
    """Miesięczny budżet marki w USD; brak wartości oznacza brak limitu."""

    brand_id: str = Field(foreign_key="brand.id", primary_key=True)
    monthly_usd: float | None = None


class BrandKit(SQLModel, table=True):
    """Fonty marki; pliki logo i fontów leżą w data/brands/<id>/branding."""

    brand_id: str = Field(foreign_key="brand.id", primary_key=True)
    heading_font: str = ""
    body_font: str = ""
    heading_file: str = ""
    body_file: str = ""
    voice_id: str = ""
    voice_name: str = ""
    voice_settings: dict = Field(default_factory=dict, sa_column=Column(JSON))  # catalog.voice.VoiceSettings
    style_note: str = ""
    caption_style: str = "highlight"  # styl napisów w rolkach: klucz z montage.CAPTION_STYLES
    graphic_layout: str = "panel"  # układ grafik: klucz z graphics.LAYOUTS
    motion_style: str = "calm"  # animacja grafik: klucz z motion.MOTION_STYLES
    tuning: dict = Field(default_factory=dict, sa_column=Column(JSON))  # dostrojenie stylów: catalog.design.Tuning


class MediaAsset(SQLModel, table=True):
    """Plik w bibliotece marki: zdjęcie, film, nagranie audio albo dokument."""

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    kind: str
    filename: str
    stored: str
    size: int
    width: int | None = None
    height: int | None = None
    description: str = ""
    tags: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=now)


class BrandSkill(SQLModel, table=True):
    """Skill marki: zmieniona instrukcja skilla z katalogu (custom=False) albo własny skill marki (custom=True)."""

    __table_args__ = (UniqueConstraint("brand_id", "key"),)

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    key: str
    custom: bool = False
    name: str = ""
    summary: str = ""
    instructions: str = ""
    updated_at: datetime = Field(default_factory=now)


class RefreshSettings(SQLModel, table=True):
    """Samoczynne odświeżanie danych kont marki (własnych i konkurencji)."""

    brand_id: str = Field(foreign_key="brand.id", primary_key=True)
    days: list[int] = Field(default_factory=list, sa_column=Column(JSON))  # dni tygodnia, 0 = poniedziałek
    time: str = "06:00"
    last_run_at: datetime | None = None
    last_result: str = ""


class Notification(SQLModel, table=True):
    """Powiadomienie o pracy w tle: gotowy raport, nowe tematy, odświeżone dane kont."""

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    kind: str
    tone: str = "ok"
    title: str
    body: str = ""
    link: str = ""
    read: bool = False
    created_at: datetime = Field(default_factory=now)


class ProductionItem(SQLModel, table=True):
    """Projekt w Produkcji: tekst materiału (scenariusz, slajdy, opis) z kontrolą agentów i akceptacją."""

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    topic_id: int | None = Field(default=None, foreign_key="topic.id")
    title: str
    brief: str = ""
    format: str
    platform: str
    status: str = "generating"
    error: str = ""
    author: str = ""
    author_model: str = ""
    content: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    review: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    feedback: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    direction: dict = Field(default_factory=dict, sa_column=Column(JSON))  # pomysł na materiał i jego forma
    alternative: dict = Field(default_factory=dict, sa_column=Column(JSON))  # druga propozycja: content i review
    segment_id: int | None = Field(default=None, foreign_key="audiencesegment.id")  # dla kogo jest materiał
    subjects: list = Field(default_factory=list, sa_column=Column(JSON))  # zdjęcia do zachowania (id materiałów)
    recordings: dict = Field(default_factory=dict, sa_column=Column(JSON))  # własne nagrania w scenach rolki (services/recordings.py)
    edited: bool = False
    auto_approved: bool = False
    created_at: datetime = Field(default_factory=now)
    updated_at: datetime = Field(default_factory=now)


class ProductionSettings(SQLModel, table=True):
    """Akceptacja materiałów marki: ręczna (domyślnie) albo automatyczna, gdy kontrola nie ma uwag."""

    brand_id: str = Field(foreign_key="brand.id", primary_key=True)
    approval: str = "manual"
    video_quality: str = "std"


class ProductionImage(SQLModel, table=True):
    """Grafika projektu: tło od generatora obrazów i gotowa grafika z tekstem, kolorami i logo marki."""

    id: int | None = Field(default=None, primary_key=True)
    item_id: int = Field(foreign_key="productionitem.id", index=True)
    index: int
    status: str = "generating"
    error: str = ""
    prompt: str = ""
    background: str = ""
    image: str = ""
    motion: str = ""  # animowana grafika MP4
    motion_clip: str = ""  # żywe tło od Kling: zostaje, żeby nowy tekst albo układ nie wymagał nowego klipu
    motion_status: str = ""  # "", generating, done, failed
    motion_error: str = ""
    updated_at: datetime = Field(default_factory=now)


class VisualReview(SQLModel, table=True):
    """Ocena wizualna gotowych grafik albo rolki (GPT ogląda obrazy): ocena, uwagi i propozycje poprawek."""

    id: int | None = Field(default=None, primary_key=True)
    item_id: int = Field(foreign_key="productionitem.id", index=True)
    kind: str  # graphics | video
    status: str = "generating"
    error: str = ""
    score: int = 0
    summary: str = ""
    issues: list[dict] = Field(default_factory=list, sa_column=Column(JSON))
    material: str = ""  # wersja ocenionego materiału: po zmianie grafik lub rolki ocena jest nieaktualna
    updated_at: datetime = Field(default_factory=now)


class ProductionVideo(SQLModel, table=True):
    """Wideo projektu: plan ujęć, lektor, klipy, muzyka i gotowy MP4. Każdy etap zapisuje swój plik."""

    id: int | None = Field(default=None, primary_key=True)
    item_id: int = Field(foreign_key="productionitem.id", index=True)
    status: str = "generating"
    stage: str = ""
    error: str = ""
    plan: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    voice_file: str = ""
    music_file: str = ""
    video_file: str = ""
    duration: float = 0.0
    updated_at: datetime = Field(default_factory=now)


class Publication(SQLModel, table=True):
    """Zaplanowana albo wykonana publikacja materiału w serwisie, z wynikami po publikacji."""

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    item_id: int = Field(foreign_key="productionitem.id", index=True)
    platform: str
    channel_id: int | None = Field(default=None, foreign_key="channel.id")  # konto marki, na które idzie materiał
    scheduled_at: datetime
    status: str = "planned"  # planned | published | skipped
    reminded: bool = False
    post_url: str = ""
    published_at: datetime | None = None
    metrics: dict = Field(default_factory=dict, sa_column=Column(JSON))  # z Zernio albo wpisane ręcznie
    # Wysyłka przez Zernio: "" (publikujesz sam) | sending | waiting (czeka u Zernio) | draft (szkic w TikToku) | failed
    delivery: str = ""
    delivery_error: str = ""
    delivery_options: dict = Field(default_factory=dict, sa_column=Column(JSON))  # zgoda: termin, widoczność, oznaczenia
    sent_at: datetime | None = None
    remote_key: str = ""  # znacznik wysyłki: po nim ponowienie rozpoznaje post, który już powstał
    remote_id: str = ""  # post w Zernio
    metrics_at: datetime | None = None
    created_at: datetime = Field(default_factory=now)


class AudienceSegment(SQLModel, table=True):
    """Segment odbiorców marki (persona): do pisania treści pod odbiorcę i do targetowania reklam."""

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    name: str
    persona: str = ""  # krótki opis osoby: kim jest, w jakiej sytuacji
    age_min: int | None = None
    age_max: int | None = None
    genders: list = Field(default_factory=list, sa_column=Column(JSON))  # "kobiety", "mężczyźni"; puste: wszyscy
    locations: list = Field(default_factory=list, sa_column=Column(JSON))
    interests: list = Field(default_factory=list, sa_column=Column(JSON))
    pains: list = Field(default_factory=list, sa_column=Column(JSON))  # problemy i obawy
    motivations: list = Field(default_factory=list, sa_column=Column(JSON))
    platforms: list = Field(default_factory=list, sa_column=Column(JSON))
    angles: list = Field(default_factory=list, sa_column=Column(JSON))  # jak do nich mówić: kąty treści
    exclusions: list = Field(default_factory=list, sa_column=Column(JSON))  # kogo wykluczyć w reklamach
    priority: int = 2  # 1 najważniejszy
    source: str = "user"  # user | agent | import
    status: str = "active"  # active | proposed | archived
    created_at: datetime = Field(default_factory=now)


class Partner(SQLModel, table=True):
    """Twórca, marka albo medium do współpracy, z etapem w lejku współprac i oceną dopasowania."""

    id: int | None = Field(default=None, primary_key=True)
    brand_id: str = Field(foreign_key="brand.id", index=True)
    name: str
    kind: str = "creator"  # creator | brand | media
    platform: str = ""
    url: str = ""
    thumbnail_url: str = ""
    followers: int | None = None
    niche: str = ""
    email: str = ""
    stage: str = "idea"  # idea | contacted | talks | active | done | rejected
    segment_ids: list = Field(default_factory=list, sa_column=Column(JSON))
    fit_score: int | None = None
    fit_reason: str = ""
    ideas: list = Field(default_factory=list, sa_column=Column(JSON))  # pomysły na współpracę od agenta
    notes: str = ""
    last_contact: date | None = None
    created_at: datetime = Field(default_factory=now)


class Profile(SQLModel, table=True):
    """Osoba, która pracuje w Studio na tym komputerze (jeden wiersz). Na razie tylko imię do powitania –
    bez hasła, bo Studio odpowiada wyłącznie na tym komputerze."""

    id: int = Field(default=1, primary_key=True)
    name: str = ""
