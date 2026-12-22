"""Rolka z projektu: plan ujęć (Reżyser wideo), lektor (ElevenLabs), klipy AI (Higgsfield), muzyka, montaż.

Każdy etap zapisuje swój wynik w planie i w plikach projektu. Ponowne uruchomienie robi tylko to, czego brakuje,
więc nowe ujęcie albo ponowny montaż nie powtarzają płatnej pracy innych etapów.
"""

import math
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from pydantic import Field, field_validator
from sqlmodel import Session, col, select

from studio.catalog.prompt_examples import MOTION, PICTURE
from studio.models import Brand, ProductionItem, ProductionVideo, now
from studio.services import (
    branding,
    costs,
    diagnostics,
    direction,
    editing,
    graphics,
    llm,
    media,
    montage,
    notifications,
    production,
    prompt_check,
    recordings,
    subjects,
    usage,
    visual_prompts,
)
from studio.services.ai import AIError, StructuredError, Tolerant, tool_schema
from studio.services.credentials import connected_secret
from studio.services.elevenlabs import PAID_PLAN, ElevenLabsClient, ElevenLabsError
from studio.services.higgsfield import IMAGE_TO_VIDEO, TEXT_TO_VIDEO, HiggsfieldClient
from studio.services.jobs import STOPPED, JobContext, JobError, is_stale, launch
from studio.services.openai import IMAGE_MODEL, OpenAIClient
from studio.services.prompts import system_prompt

VIDEO_FORMATS = {"short_video", "long_video"}
# Z podłączonym OpenAI każda scena dostaje najpierw kadr w stylu marki (wzorce z Brandingu), który Kling ożywia:
# ujęcia wyglądają spójnie i jak marka, a nie jak przypadkowe klipy z opisu.
FRAME_TOKENS = {"input": 1200, "output": 1600}  # do wyceny kadru: wzorce stylu na wejściu, obraz 1024×1536
SUBJECT_TOKENS = 1600  # do wyceny: jedno zdjęcie do zachowania na wejściu
MIN_SCENE, MAX_CLIP = 1.5, 15
SILENT_SCENE = 4.0  # długość sceny w rolce bez lektora
SPEECH_CHARS_PER_SECOND = 14  # tempo lektora ElevenLabs po polsku: do wyceny, zanim powstanie nagranie
CAPTION_SPACE = "the top quarter and the middle of the lower half stay free of key details"
NO_MUSIC_PLAN = ("Rolka bez muzyki: muzyka przez API ElevenLabs wymaga płatnego planu. Po zmianie planu kliknij "
                 "„Dodaj muzykę”.")


class Shot(Tolerant):
    visual: str = Field(max_length=1200)
    motion: str = Field(default="", max_length=500)
    material_id: int | None = None

    @field_validator("material_id", mode="before")
    @classmethod
    def _material(cls, value):
        return int(value) if str(value or "").isdigit() else None


class VideoPlanForm(Tolerant):
    style: str = Field(min_length=20, max_length=600)
    shots: list[Shot] = Field(min_length=1, max_length=20)
    music: str = Field(default="", max_length=600)


PLAN_SCHEMA = tool_schema(VideoPlanForm)


def size_of(item: ProductionItem) -> tuple[tuple[int, int], str]:
    """Rozmiar i proporcje: długie wideo na YouTube poziomo, wszystko inne pionowo (rolki, Shorts, TikTok)."""
    if item.format == "long_video" and item.platform == "youtube":
        return (1920, 1080), "16:9"
    return (1080, 1920), "9:16"


def video_of(session: Session, item_id: int) -> ProductionVideo | None:
    video = session.exec(select(ProductionVideo).where(ProductionVideo.item_id == item_id)
                         .order_by(col(ProductionVideo.id).desc())).first()
    if video and video.status == "generating" and is_stale(video.updated_at):
        video.status, video.error = "failed", STOPPED
        session.add(video)
        session.commit()
        session.refresh(video)
    return video


def folder(data_dir: Path, item: ProductionItem) -> Path:
    return graphics.folder(data_dir, item) / "wideo"


def view(video: ProductionVideo | None) -> dict | None:
    if video is None:
        return None
    scenes = [{**{key: scene.get(key) for key in ("index", "voice", "visual", "source", "recording", "status", "error")},
               "duration": recordings.length(scene), "frame": bool(scene.get("frame_file"))}
              for scene in video.plan.get("scenes", [])]
    return {"id": video.id, "status": video.status, "stage": video.stage, "error": video.error, "scenes": scenes,
            "duration": video.duration, "ready": bool(video.video_file), "updated_at": video.updated_at,
            "edited": bool(video.plan.get("edit")), "edit_ready": bool(video.plan.get("edit_ready")),
            "music_note": video.plan.get("music_note", "")}


# --- uruchamianie --------------------------------------------------------------------------------------------


def start(context: JobContext, item_id: int, reset: str = "", scene: int | None = None,
          visual: str = "") -> ProductionVideo:
    """Rusza produkcję w tle. reset: "voice" (nowy lektor po zmianie tekstu), "clip" (nowe ujęcie sceny),
    "montage" (tylko ponowny montaż), "music" (muzyka od nowa, np. po zmianie planu ElevenLabs); pusty: wszystko, czego jeszcze brakuje."""
    with Session(context.engine) as session:
        item = session.get(ProductionItem, item_id)
        _require(session, context.box, item)
        video = video_of(session, item_id)
        costs.ensure_budget(session, item.brand_id)
        video = video or ProductionVideo(item_id=item_id)
        if reset == "voice" and video.plan.get("edit"):
            raise JobError("Ta rolka ma Twój montaż, a nowy lektor zmieni czasy zdań. Najpierw wróć w edytorze do wersji Załogi.")
        _reset(video, reset, scene, visual)
        if reset == "clip":
            recordings.forget(session, item, scene)  # klip AI zamiast własnego nagrania
        video.status, video.error, video.updated_at = "generating", "", now()
        session.add(video)
        session.commit()
        session.refresh(video)
    launch(context, produce, video.id)
    return video


def _require(session: Session, box, item: ProductionItem) -> None:
    if item.format not in VIDEO_FORMATS:
        raise JobError("Wideo powstaje dla projektów krótkiego i długiego wideo.")
    if item.status not in {"to_approve", "approved"}:
        raise JobError("Wideo przygotujesz, gdy scenariusz jest gotowy.")
    problem = llm.missing(session, box, item.brand_id, ["video_director"])
    for provider, name in (("elevenlabs", "ElevenLabs (lektor i muzyka)"), ("higgsfield", "Higgsfield (klipy AI)")):
        if not problem and connected_secret(session, box, provider) is None:
            problem = f"Podłącz {name} w Integracjach, żeby przygotować wideo."
    if not problem and subjects.chosen(session, item) and connected_secret(session, box, "openai") is None:
        problem = "Podłącz OpenAI w Integracjach: bez niego rolka nie zachowa produktu ani osoby ze zdjęć."
    if problem:
        raise JobError(problem)
    video = video_of(session, item.id)
    if video and video.status == "generating":
        raise JobError("Wideo już powstaje. Poczekaj na wynik.")


def quote(context: JobContext, item_id: int, reset: str = "", scene: int | None = None) -> dict:
    """Wycena przed zleceniem: tylko etapy, które start() naprawdę wykona. Ceny klipów podaje Higgsfield
    (zapytanie o wycenę nic nie kosztuje), lektor i muzyka z cennika Studio."""
    with Session(context.engine) as session, context.http() as http:
        item = session.get(ProductionItem, item_id)
        _require(session, context.box, item)
        current = video_of(session, item_id)
        video = ProductionVideo(item_id=item_id, plan=dict(current.plan) if current else {},
                                voice_file=current.voice_file if current else "",
                                music_file=current.music_file if current else "")
        _reset(video, reset, scene)
        planned = bool(video.plan.get("scenes"))
        scenes = video.plan.get("scenes") or [
            {"index": index, "voice": str(part.get("voice", "")).strip(), "duration": 0.0, "clip_file": "",
             **_recorded(recordings.of(item, index))} for index, part in enumerate(item.content.get("script", []))]
        if not scenes:
            raise JobError("Projekt nie ma scenariusza w scenach. Poproś agentów o poprawkę szkicu.")
        durations = [s["duration"] for s in scenes] if video.voice_file else _speech_durations(scenes)
        prices = costs.price_table(session)
        lines = []
        if not planned:
            lines.append({"label": "Plan ujęć (Reżyser wideo)", "usd": None, "note": "kilka centów"})
        if not video.voice_file and (chars := len(_narration(scenes))):
            lines.append({"label": f"Lektor ElevenLabs ({chars} znaków)", "usd": chars * prices.get("elevenlabs:tts", 0)})
        quality = production.settings_for(session, item.brand_id).video_quality
        framed = connected_secret(session, context.box, "openai") is not None
        model = (IMAGE_TO_VIDEO if framed else TEXT_TO_VIDEO)[quality]
        frame_input = FRAME_TOKENS["input"] + SUBJECT_TOKENS * len(subjects.chosen(session, item))
        frame_usd = (frame_input * prices.get(f"{IMAGE_MODEL}:input", 0)
                     + FRAME_TOKENS["output"] * prices.get(f"{IMAGE_MODEL}:output", 0))
        clips = HiggsfieldClient(connected_secret(session, context.box, "higgsfield"), http)
        estimates: dict[int, float] = {}
        for part, duration in zip(scenes, durations, strict=True):
            if part["clip_file"] or part["source"] != "ai":
                continue
            body = _clip_body(item, part.get("visual") or "scene", "", duration,
                              "https://example.com/kadr.png" if framed else "")
            try:
                estimates.setdefault(body["duration"], clips.estimate(model, body)[0])
            except AIError as error:
                raise JobError(str(error)) from error
            if framed:
                lines.append({"label": f"Kadr w stylu marki, scena {part['index'] + 1} (OpenAI)", "usd": frame_usd})
            price = estimates[body["duration"]]
            lines.append({"label": f"Klip AI, scena {part['index'] + 1} ({body['duration']} s)",
                          "usd": price or None, "note": "" if price else "Higgsfield nie podał ceny"})
        if not video.music_file and not video.plan.get("music_note") and (video.plan.get("music") or not planned):
            seconds = round(sum(recordings.length({**scene, "duration": duration})
                                for scene, duration in zip(scenes, durations, strict=True)))
            lines.append({"label": f"Muzyka ElevenLabs ({seconds} s)", "usd": seconds * prices.get("elevenlabs:music", 0)})
        return {"lines": lines, "total": round(sum(line["usd"] or 0 for line in lines), 2),
                "quality": production.settings_for(session, item.brand_id).video_quality, "all_ai": not planned}


def _recorded(chosen: dict | None) -> dict:
    """Pola sceny z własnym nagraniem albo, bez niego, sceny z klipem AI."""
    if not chosen:
        return {"source": "ai"}
    return {"source": "material", "material_id": chosen["asset_id"], "recording": chosen}


def set_recording(context: JobContext, item_id: int, scene: int, chosen: dict | None) -> None:
    """Wstawia do sceny własne nagranie (asset_id, start, end, sound) albo je zdejmuje. Nic nie kosztuje: gotowa rolka od razu
    montuje się na nowo, a zapłacony wcześniej klip AI czeka i wraca po zdjęciu nagrania."""
    with Session(context.engine) as session:
        item = session.get(ProductionItem, item_id)
        video = video_of(session, item_id)
        if video and video.status == "generating":
            raise JobError("Wideo właśnie powstaje. Poczekaj na wynik.")
        if video and video.plan.get("edit"):
            raise JobError("Ta rolka ma Twój montaż. Zmień nagranie w edytorze.")
        ready = bool(video and video.video_file)
        if ready:
            costs.ensure_budget(session, item.brand_id)  # bez tego gotowa rolka zostałaby bez nowego montażu
        if chosen is not None:
            recordings.choose(session, context.data_dir, item, scene, **chosen)
        else:
            recordings.forget(session, item, scene)
        if video and scene < len(video.plan.get("scenes", [])):
            current = video.plan["scenes"][scene]
            before = current.get("before")
            if before is None:  # nagranie wybrane przed zleceniem nie ma poprzednika: pod nim czeka klip AI do zlecenia
                before = ({"source": "ai", "material_id": None, "clip_file": ""} if current.get("recording")
                          else {key: current.get(key) for key in ("source", "material_id", "clip_file")})
            if picked := recordings.of(item, scene):
                fields = {**_recorded(picked), "before": before, "clip_file": f"material:{picked['asset_id']}", "status": "done"}
            else:  # wraca to, co było w scenie przed nagraniem, albo klip AI do zlecenia
                fields = {**before, "before": None, "recording": None, "status": "done" if before["clip_file"] else "pending"}
            video.video_file = ""
            video.plan = {**video.plan, "crew_file": ""}
            _update_scene(session, video, scene, error="", **fields)
        session.commit()
        ready = ready and all(s["clip_file"] for s in video.plan["scenes"])
    if ready:
        start(context, item_id, "montage")


def _narration(scenes: list[dict]) -> str:
    return " ".join(scene["voice"] for scene in scenes if scene.get("voice"))


def _speech_durations(scenes: list[dict]) -> list[float]:
    if not _narration(scenes):
        return [SILENT_SCENE] * len(scenes)
    durations = [max(len(s["voice"]) / SPEECH_CHARS_PER_SECOND, MIN_SCENE) for s in scenes]
    durations[-1] += editing.END_PAUSE
    return durations


def _clip_body(item: ProductionItem, visual: str, movement: str, duration: float, frame_url: str = "",
               faithful: bool = False) -> dict:
    """Klip z opisu albo, z kadrem, ożywienie kadru: proporcje i wygląd wynikają wtedy z samego kadru."""
    body = {"prompt": visual_prompts.clip(visual, movement, bool(frame_url), faithful),
            "duration": max(3, min(MAX_CLIP, math.ceil(duration))), "sound": "off"}
    if frame_url:
        return {**body, "image_url": frame_url}
    return {**body, "aspect_ratio": size_of(item)[1]}


def _reset(video: ProductionVideo, reset: str, scene: int | None, visual: str = "") -> None:
    plan = dict(video.plan)
    if reset == "voice":
        video.voice_file = ""
        plan.pop("captions", None)
        plan.pop("words", None)
    if reset == "clip" and scene is not None:
        # Poprawiony opis obejmuje już ruch: poprzedni mógłby do niego nie pasować.
        changed = {"visual": visual, "motion": ""} if visual else {}
        plan["scenes"] = [{**s, "clip_file": "", "status": "pending", "source": "ai", "recording": None, "before": None, **changed}
                          if s["index"] == scene else s for s in plan.get("scenes", [])]
    if reset == "music":
        video.music_file = ""
        plan.pop("music_note", None)
    if reset in {"voice", "clip", "montage", "music"}:
        video.video_file = ""
        plan.pop("crew_file", None)  # stara wersja Załogi nie pasuje już do ujęć albo dźwięku
    video.plan = plan


@contextmanager
def _reported(context: JobContext, session: Session, video: ProductionVideo) -> Iterator[None]:
    """Wynik zadania na ekranie i w powiadomieniu: gotowa rolka albo powód, dla którego nie powstała."""
    item = session.get(ProductionItem, video.item_id)
    link = f"/marka/{item.brand_id}/produkcja?widok=projekty&projekt={item.id}"
    try:
        yield
    except (AIError, costs.BudgetExceeded, montage.MontageError) as error:
        details = getattr(error, "diagnostics", "")
        if details:
            diagnostics.save(context.log_dir, "wideo", details)
        video.status, video.stage = "failed", ""
        video.error = str(error) + (" Szczegóły zapisano w folderze data/logs." if details else "")
        notifications.notify(session, item.brand_id, "production", f"Wideo nie powstało: {item.title}", video.error, link, "error")
    else:
        video.status, video.stage = "done", ""
        notifications.notify(session, item.brand_id, "production", f"Wideo gotowe: {item.title}",
                             f"Rolka {video.duration:.0f} s jest gotowa do obejrzenia.", link)
    _save(session, video)


def assemble(context: JobContext, video_id: int) -> None:
    """Sam montaż z gotowych plików."""
    with Session(context.engine) as session:
        video = session.get(ProductionVideo, video_id)
        with _reported(context, session, video):
            _montage(session, context.data_dir, video)


def produce(context: JobContext, video_id: int) -> None:
    with Session(context.engine) as session, context.http() as http:
        video = session.get(ProductionVideo, video_id)
        item = session.get(ProductionItem, video.item_id)
        brand = session.get(Brand, item.brand_id)
        base = folder(context.data_dir, item)
        base.mkdir(parents=True, exist_ok=True)
        with _reported(context, session, video):
            if not video.plan.get("scenes"):
                _stage(session, video, "Reżyser wideo planuje ujęcia")
                director, _ = llm.brain_for(session, context.box, http, brand.id, "video_director")
                video.plan = plan_video(session, context.data_dir, brand, item, director)
                _save(session, video)
            voices = ElevenLabsClient(connected_secret(session, context.box, "elevenlabs"), http)
            if not video.voice_file:
                _stage(session, video, "Lektor nagrywa tekst")
                _voice(session, brand, video, voices, base)
            pending = [s["index"] for s in video.plan["scenes"] if not s.get("clip_file")]
            if pending:
                tools = Tools(HiggsfieldClient(connected_secret(session, context.box, "higgsfield"), http),
                              _painter(session, context, http), branding.style_references(context.data_dir, brand.id),
                              subjects.photos(context.data_dir, subjects.chosen(session, item), subjects.GENERATOR_SIDE))
                for index in pending:
                    _stage(session, video, f"Ujęcie {index + 1} z {len(video.plan['scenes'])}")
                    _clip(session, context, brand, item, video, index, tools, base)
            failed = [s for s in video.plan["scenes"] if s.get("status") == "failed"]
            if failed:
                raise AIError(f"Nie powstało {len(failed)} z {len(video.plan['scenes'])} ujęć. "
                              "Spróbuj „Nowe ujęcie” przy scenach z błędem.")
            if not video.music_file and video.plan.get("music") and not video.plan.get("music_note"):
                _stage(session, video, "Muzyka")
                _music(session, brand, video, voices, base)
            _stage(session, video, "Montaż")
            _montage(session, context.data_dir, video)


def _stage(session: Session, video: ProductionVideo, text: str) -> None:
    video.stage = text
    _save(session, video)


def _save(session: Session, video: ProductionVideo) -> None:
    video.updated_at = now()
    video.plan = dict(video.plan)  # nowa wartość: SQLAlchemy zapisze zmienione pole JSON
    session.add(video)
    session.commit()


# --- etapy ---------------------------------------------------------------------------------------------------


def _room(scenes: list[dict]) -> str:
    """Pod lektorem muzyka zostawia miejsce na głos, a w rolce bez słów niesie całość."""
    return "leaves space for a voice-over" if _narration(scenes) else "carries the film on its own, no voice-over"


def plan_prompt(session: Session, item: ProductionItem, keep: str = "") -> str:
    scenes = item.content.get("script", [])
    lines = [f"{i}. [{s.get('time', '')}] Obraz: {s.get('visual', '')} | Głos: {s.get('voice', '')} | "
             f"Napis: {s.get('on_screen', '')}" for i, s in enumerate(scenes, 1)]
    assets = [a for a in media.assets_of(session, item.brand_id) if a.kind in {"video", "image"}][:30]
    library = "\n".join(f"- id {a.id}: {media.KINDS[a.kind]}, {a.filename}"
                        f"{' – ' + a.description if a.description else ''}" for a in assets) or "brak"
    _, ratio = size_of(item)
    return f"""Zaplanuj ujęcia rolki ({ratio}) do scenariusza poniżej: dokładnie jedno ujęcie na scenę ({len(scenes)}).
Każde ujęcie powstaje w dwóch krokach: generator obrazów rysuje pierwszy kadr (style i visual), a Kling go ożywia
(motion). Dlatego wygląd i ruch opisujesz osobno, po angielsku.

{direction.text(item)}

style: wspólny styl rolki, wynikający z pomysłu: technika i narzędzie, światło, paleta nazwana słowami, faktura
i wykończenie, takie, jakie miałoby prawdziwe nagranie tej sytuacji. Do 50 słów.

{keep}

Dla każdej sceny:
- visual: pierwszy kadr, chwila tuż przed ruchem, bez powtarzania stylu. Tak długi, jak potrzebuje pomysł (od dwóch zdań do
  150 słów), i tak dokładny, żeby dwóch ilustratorów narysowało to samo: rodzaj, liczba, skala, układ, skąd patrzymy. Osoba albo
  przedmiot, który wraca, ma w każdej scenie te same cechy, opisane tymi samymi słowami (wiek, włosy,
  ubranie, kolor), bo generator nie pamięta poprzedniej sceny;
- motion: tylko to, co się zmienia, 10–40 słów, z nazwaną wprost pracą kamery (slow push-in, tracking left, static). Tempo
  wynika z pomysłu: czasem przez całe ujęcie rusza się jedna rzecz. Tyle, ile zmieści się w czasie sceny. Bez opisu wyglądu i bez cięć;
- material_id: id nagrania albo zdjęcia z biblioteki marki, jeśli naprawdę pasuje do sceny (wtedy Studio użyje go
  zamiast klipu AI); w innym razie puste.
Rytm i hak:
- scena 1 daje powód, żeby zostać: zaczyna się w środku czynności albo od czegoś, co odbiorca zna, i od razu widać, o czym to;
- gdy materiał stoi na faktach, sceny mają podzielone role, na przykład kto mówi, co to pokazuje i co z tego wynika. Zmiana ujęcia
  wnosi nową informację, a nie tylko nowy obrazek;
- eksperta i świadka pokazujesz wyłącznie z nagrania w bibliotece marki. Nie twórz postaci, która go udaje;
- kolejne ujęcia prowadzą pomysł. Zwykle zmieniają plan i kierunek ruchu, ale pomysł może wymagać jednego uporczywego kadru;
- obraz dodaje coś, czego lektor nie mówi: skutek, reakcję, szczegół;
- górna część kadru (ok. 25%) i środek dolnej połowy bez kluczowych elementów: tam Studio stawia tekst na ekranie
  i napisy. Zakaz napisów, logo, osób publicznych i twarzy dzieci dopisuje Studio.
{PICTURE}
{MOTION}
music: podkład po angielsku, 25–45 słów: gatunek, który pasuje do marki, nastrój, który niesie
pomysł, 2–3 instrumenty, tempo w BPM, tonacja i przebieg (jak się zaczyna, gdzie
narasta, jak się kończy). Zakończ „instrumental only, {_room(scenes)}”. Bez nazw artystów i utworów.

Temat: {item.title}. Hak: {item.content.get('hook', '')}
Wskazówki realizacyjne autora: {item.content.get('notes', '') or 'brak'}
Scenariusz:
{chr(10).join(lines)}

Biblioteka marki:
{library}"""


def plan_video(session: Session, data_dir: Path, brand: Brand, item: ProductionItem, director: llm.Brain) -> dict:
    script = item.content.get("script", [])
    if not script:
        raise AIError("Projekt nie ma scenariusza w scenach. Poproś agentów o poprawkę szkicu.")
    direction.of(session, brand, item, "video_director", director)
    kept = subjects.chosen(session, item)
    keep = subjects.brief(kept)
    try:
        form, completion = director.structured(system_prompt(session, brand, "video_director"),
                                               plan_prompt(session, item, keep), "zapisz_plan_wideo",
                                               "Zapisuje plan ujęć rolki.", PLAN_SCHEMA, VideoPlanForm.model_validate,
                                               images=subjects.photos(data_dir, kept, subjects.READER_SIDE))
    except StructuredError as error:
        usage.record(session, brand.id, "video_director", "video_plan", error.completion)
        raise
    usage.record(session, brand.id, "video_director", "video_plan", completion)
    known = {a.id: a for a in media.assets_of(session, brand.id) if a.kind in {"video", "image"}}
    scenes = []
    planned = [form.shots[min(index, len(form.shots) - 1)] for index in range(len(script))]
    checked = prompt_check.improve(session, brand, "video_director", director, f"{direction.text(item)}\n\n{keep}", form.style,
                                   [prompt_check.Shot(shot.visual, shot.motion) for shot in planned],
                                   [str(part.get("voice", "")) for part in script], CAPTION_SPACE)
    for index, (part, shot, final) in enumerate(zip(script, planned, checked, strict=True)):
        material = shot.material_id if shot.material_id in known else None
        recorded = recordings.of(item, index)
        scenes.append({"index": index, "voice": str(part.get("voice", "")).strip(), "visual": final.visual,
                       "motion": final.motion,
                       "on_screen": str(part.get("on_screen", "")).strip(),
                       "source": "material" if material else "ai", "material_id": material,
                       "duration": 0.0, "clip_file": "", "status": "pending", "error": "",
                       **(_recorded(recorded) if recorded else {})})
    return {"scenes": scenes, "style": form.style, "music": form.music}


def _voice(session: Session, brand: Brand, video: ProductionVideo, voices: ElevenLabsClient, base: Path) -> None:
    kit = branding.kit_of(session, brand.id)
    scenes = video.plan["scenes"]
    narration = _narration(scenes)
    video.voice_file = "lektor.mp3"
    if not narration:  # rolka bez słów: cisza w miejscu lektora, a obraz i muzyka niosą całość
        for scene in scenes:
            scene["duration"] = SILENT_SCENE
        montage.silence(base / video.voice_file, SILENT_SCENE * len(scenes))
        video.plan = {**video.plan, "scenes": scenes, "words": []}
        _save(session, video)
        return
    voice_id = kit.voice_id or _first_voice(voices)
    costs.ensure_budget(session, brand.id)
    audio, alignment = voices.speak(narration, voice_id, branding.voice_settings_of(kit).model_dump())
    usage.record_units(session, brand.id, "elevenlabs", "video_voice", len(narration), model="tts")
    (base / video.voice_file).write_bytes(audio)
    timings, words = timeline(scenes, alignment)
    for scene, duration in zip(scenes, timings, strict=True):
        scene["duration"] = duration
    video.plan = {**{k: v for k, v in video.plan.items() if k != "captions"}, "scenes": scenes, "words": words}
    _save(session, video)


def _music(session: Session, brand: Brand, video: ProductionVideo, voices: ElevenLabsClient, base: Path) -> None:
    """Muzyka pod lektorem. Bez płatnego planu ElevenLabs rolka powstaje bez niej, z uwagą na ekranie."""
    seconds = sum(map(recordings.length, video.plan["scenes"]))
    costs.ensure_budget(session, brand.id)
    try:
        audio = voices.music(video.plan["music"], seconds)
    except ElevenLabsError as error:
        if error.code != PAID_PLAN:
            raise
        video.plan = {**video.plan, "music_note": NO_MUSIC_PLAN}
        _save(session, video)
        return
    usage.record_units(session, brand.id, "elevenlabs", "video_music", round(seconds), model="music")
    video.music_file = "muzyka.mp3"
    (base / video.music_file).write_bytes(audio)
    _save(session, video)


def _first_voice(voices: ElevenLabsClient) -> str:
    available = voices.voices()
    if not available:
        raise AIError("Konto ElevenLabs nie ma żadnego głosu. Dodaj głos w ElevenLabs albo wybierz go w Brandingu.")
    return available[0]["id"]


def timeline(scenes: list[dict], alignment: dict) -> tuple[list[float], list[dict]]:
    """Długość każdej sceny i czasy słów z nagrania lektora (z nich powstają napisy w stylu marki)."""
    chars = alignment.get("characters", [])
    starts = alignment.get("character_start_times_seconds", [])
    ends = alignment.get("character_end_times_seconds", [])
    words: list[dict] = []
    current = None
    for char, start, end in zip(chars, starts, ends, strict=False):
        if char.isspace():
            current = None
            continue
        if current is None:
            current = {"text": "", "start": start, "end": end}
            words.append(current)
        current["text"] += char
        current["end"] = end
    speech_end = ends[-1] if ends else 0.0

    # Scena zaczyna się od swojego pierwszego słowa: słowa liczymy kolejno, bo narracja to sceny złączone spacją.
    boundaries, position = [], 0
    for scene in scenes:
        boundaries.append(words[position]["start"] if position < len(words) else speech_end)
        position += len(scene["voice"].split())
    boundaries[0] = 0.0
    durations = []
    for index in range(len(scenes)):
        end = boundaries[index + 1] if index + 1 < len(scenes) else speech_end + editing.END_PAUSE
        durations.append(round(max(end - boundaries[index], MIN_SCENE), 3))

    return durations, words


def words_of(plan: dict) -> list[dict]:
    """Czasy słów lektora. Plany sprzed 0.24.0 mają gotowe napisy: słowa odtwarzamy z nich (bez czasów słów
    rozkładamy je równo w czasie napisu)."""
    if "words" in plan:
        return plan["words"]
    words = []
    for caption in plan.get("captions", []):
        texts = caption["text"].split()
        step = (caption["end"] - caption["start"]) / max(len(texts), 1)
        starts = [start for start, _ in caption.get("words", [])] or \
            [caption["start"] + step * index for index in range(len(texts))]
        if len(starts) != len(texts):
            starts = [caption["start"] + step * index for index in range(len(texts))]
        ends = [*starts[1:], caption["end"]]
        words += [{"text": text, "start": start, "end": end} for text, start, end in zip(texts, starts, ends,
                                                                                        strict=True)]
    return words


def _update_scene(session: Session, video: ProductionVideo, index: int, **fields) -> None:
    """Zmienia jedną scenę w świeżej kopii planu: po każdym zapisie plan wczytuje się z bazy na nowo."""
    scenes = [{**s, **fields} if s["index"] == index else s for s in video.plan["scenes"]]
    video.plan = {**video.plan, "scenes": scenes}
    _save(session, video)


@dataclass(frozen=True)
class Tools:
    clips: HiggsfieldClient
    painter: OpenAIClient | None  # bez OpenAI klipy powstają z samego opisu
    style: list[bytes]
    subjects: list[bytes]  # zdjęcia do zachowania w każdym kadrze


def _painter(session: Session, context: JobContext, http) -> OpenAIClient | None:
    key = connected_secret(session, context.box, "openai")
    return OpenAIClient(key, http) if key else None


def _frame(session: Session, brand: Brand, item: ProductionItem, video: ProductionVideo, index: int, visual: str,
           tools: Tools, base: Path) -> tuple[str, str]:
    """Pierwszy kadr sceny w stylu marki: nazwa pliku i publiczny adres kadru w Higgsfield."""
    size, _ = size_of(item)
    ready = [s["frame_file"] for s in video.plan["scenes"] if s["index"] != index and s.get("frame_file")]
    series = [(base / ready[0]).read_bytes()] if tools.subjects and ready else []
    picture, completion = tools.painter.image(visual_prompts.first_frame(visual, size, bool(tools.subjects)),
                                              "1536x1024" if size[0] > size[1] else "1024x1536",
                                              references=visual_prompts.References(tools.subjects, series, tools.style))
    usage.record(session, brand.id, "video_director", "video_frame", completion)
    name = f"kadr-{index + 1}-{now():%Y%m%d%H%M%S}.png"
    (base / name).write_bytes(picture)
    for old in base.glob(f"kadr-{index + 1}-*.png"):
        if old.name != name:
            old.unlink()
    return name, tools.clips.upload(picture, "image/png")


def _clip(session: Session, context: JobContext, brand: Brand, item: ProductionItem, video: ProductionVideo,
          index: int, tools: Tools, base: Path) -> None:
    scene = dict(video.plan["scenes"][index])
    if scene["source"] == "material":
        asset = next((a for a in media.assets_of(session, brand.id) if a.id == scene["material_id"]), None)
        if asset is not None:
            _update_scene(session, video, index, clip_file=f"material:{asset.id}", status="done", error="")
            return
        scene["source"] = "ai"  # materiał usunięto z biblioteki: ujęcie AI zamiast niego
    quality = production.settings_for(session, brand.id).video_quality
    model = (IMAGE_TO_VIDEO if tools.painter else TEXT_TO_VIDEO)[quality]
    clips = tools.clips
    try:
        costs.ensure_budget(session, brand.id)
        visual = visual_prompts.in_style(scene["visual"], video.plan.get("style", ""))
        frame, frame_url = _frame(session, brand, item, video, index, visual, tools, base) if tools.painter else ("", "")
        body = _clip_body(item, visual, scene.get("motion", ""), scene["duration"], frame_url, bool(tools.subjects))
        price, answer = clips.estimate(model, body)
        if price <= 0:  # bez ceny klip nie trafiłby do Kosztów: zapisujemy odpowiedź, żeby poprawić odczyt
            diagnostics.save(context.log_dir, "wycena-higgsfield", f"model: {model}\nodpowiedź /estimate: {answer}")
        url = clips.generate(model, body, idempotency_key=f"studio-{video.id}-{index}-{now():%Y%m%d%H%M%S}")
        name = f"ujecie-{index + 1}-{now():%Y%m%d%H%M%S}.mp4"
        (base / name).write_bytes(clips.download(url))
        usage.record_usd(session, brand.id, "higgsfield", "video_clip", price, model=model)
        for old in base.glob(f"ujecie-{index + 1}-*.mp4"):
            if old.name != name:
                old.unlink()
        _update_scene(session, video, index, source="ai", recording=None, clip_file=name, frame_file=frame, status="done", error="")
    except (AIError, costs.BudgetExceeded) as error:
        if isinstance(error, AIError) and error.diagnostics:
            diagnostics.save(context.log_dir, "wideo", error.diagnostics)
        _update_scene(session, video, index, source="ai", status="failed", error=str(error))


def reel_of(session: Session, data_dir: Path, item: ProductionItem, video: ProductionVideo) -> editing.Reel:
    return editing.Reel(session, data_dir, session.get(Brand, item.brand_id), item, video, folder(data_dir, item),
                        size_of(item)[0], words_of(video.plan))


def edit_of(reel: editing.Reel) -> editing.Edit:
    """Montaż poprawiony w edytorze, a bez niego ten, który ułożyła Załoga."""
    return editing.saved(reel.video) or editing.crew(reel, _titles(reel.item, reel.video.plan["scenes"]))


def shown_scenes(session: Session, data_dir: Path, item: ProductionItem, video: ProductionVideo) -> list[tuple[dict, float, float]]:
    """Sceny widoczne w gotowej rolce: scena, środek jej pierwszego ujęcia i jego długość."""
    reel = reel_of(session, data_dir, item, video)
    edit = edit_of(reel) if video.plan.get("edit_ready") else editing.crew(reel, _titles(item, video.plan["scenes"]))
    shown, position = {}, 0.0
    for clip in edit.clips:
        kind, _, number = clip.source.partition(":")
        if kind == "scene":
            shown.setdefault(int(number), (video.plan["scenes"][int(number)], position + clip.length / 2, clip.length))
        position += clip.length
    return [shown[number] for number in sorted(shown)]


def _montage(session: Session, data_dir: Path, video: ProductionVideo) -> None:
    """Rolka z zapisanego montażu. Wersja Załogi zostaje obok poprawionej, dopóki pasuje do ujęć i lektora."""
    reel = reel_of(session, data_dir, session.get(ProductionItem, video.item_id), video)
    edited = bool(video.plan.get("edit"))
    work = reel.base / "montaz"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    name = f"{'edycja' if edited else 'rolka'}-{now():%Y%m%d%H%M%S%f}.mp4"
    try:
        video.duration = editing.render(reel, edit_of(reel), work, reel.base / name)
    except editing.EditError as error:
        raise AIError(str(error)) from error
    finally:
        shutil.rmtree(work, ignore_errors=True)
    video.video_file = name
    video.plan = {**video.plan, "edit_ready": edited, "crew_file": video.plan.get("crew_file", "") if edited else name}
    for old in [*reel.base.glob("rolka-*.mp4"), *reel.base.glob("edycja-*.mp4")]:
        if old.name not in {name, video.plan["crew_file"]}:
            old.unlink()
    _save(session, video)


def _titles(item: ProductionItem, scenes: list[dict]) -> list[str]:
    """Tekst na ekranie każdej sceny: z planu, a w planach sprzed 0.29.0 ze scenariusza."""
    script = item.content.get("script", [])
    return [str(scene.get("on_screen") or (script[scene["index"]].get("on_screen", "") if scene["index"] < len(script) else "")
                ).strip() for scene in scenes]


# --- edytor --------------------------------------------------------------------------------------------------


def editable(session: Session, item: ProductionItem) -> ProductionVideo:
    """Rolka, którą można otworzyć w edytorze."""
    video = video_of(session, item.id)
    if video and video.status == "generating":
        raise JobError("Wideo właśnie powstaje. Poczekaj na wynik.")
    if not video or not video.voice_file or not all(s.get("clip_file") for s in video.plan.get("scenes", [{}])):
        raise JobError("Najpierw przygotuj wideo. Edytor otwiera złożoną rolkę.")
    return video


def save_edit(session: Session, video: ProductionVideo, edit: editing.Edit) -> None:
    """Zapisuje montaż człowieka. Plik rolki zmienia się dopiero po „Zapisz nową wersję”."""
    video.plan = {**video.plan, "edit": edit.model_dump(), "edit_ready": False}
    session.add(video)
    session.commit()


def render_edit(context: JobContext, item_id: int) -> None:
    """Montuje rolkę od nowa. Nic nie kosztuje i nie wymaga kluczy, więc działa także przy wyczerpanym budżecie."""
    with Session(context.engine) as session:
        video = editable(session, session.get(ProductionItem, item_id))
        video.status, video.stage, video.error, video.updated_at = "generating", "Montaż", "", now()
        session.add(video)
        session.commit()
        launch(context, assemble, video.id)


def drop_edit(context: JobContext, item_id: int) -> None:
    """Wraca do wersji Załogi: z jej pliku, a gdy ujęcia się zmieniły, z nowego montażu."""
    with Session(context.engine) as session:
        item = session.get(ProductionItem, item_id)
        video = editable(session, item)
        base, plan = folder(context.data_dir, item), dict(video.plan)
        plan.pop("edit", None)
        video.plan = {**plan, "edit_ready": False}
        crew_file = base / plan["crew_file"] if plan.get("crew_file") else None
        ready = crew_file is not None and crew_file.is_file()
        if ready:
            video.video_file, video.duration, video.updated_at = crew_file.name, montage.probe(crew_file)[0], now()
            for old in base.glob("edycja-*.mp4"):
                old.unlink()
        session.add(video)
        session.commit()
    if not ready:
        render_edit(context, item_id)


def remove_all(session: Session, item: ProductionItem) -> None:
    for video in session.exec(select(ProductionVideo).where(ProductionVideo.item_id == item.id)).all():
        session.delete(video)
