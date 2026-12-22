"""Produkcja tekstów: szkic od Scenarzysty albo Copywritera, kontrola Strażnika marki i Kontroli jakości, akceptacja.

Szkic powstaje w tle. Gdy marka ma akceptację automatyczną, materiał bez uwag kontroli zatwierdza się sam.
"""

from pydantic import Field, field_validator
from sqlmodel import Session, col, select

from studio.catalog.agents import AGENTS_BY_KEY, COLLABORATION
from studio.catalog.process import FORMAT_NAMES, PLATFORM_NAMES
from studio.models import AudienceSegment, Brand, ProductionItem, ProductionSettings, TeamMember, Topic, now
from studio.services import costs, diagnostics, direction, graphics, llm, media, notifications, people, samples, usage
from studio.services.ai import AIError, StructuredError, Tolerant, rating, text, tool_schema
from studio.services.claude import ClaudeClient
from studio.services.credentials import connected_secret
from studio.services.jobs import STOPPED, JobContext, JobError, is_stale, launch
from studio.services.llm import Brain
from studio.services.openai import OpenAIClient
from studio.services.prompts import member_of, system_prompt

VIDEO = {"short_video", "long_video"}
STATS_WINDOW = 20


def _texts(value, limit: int, count: int) -> list[str]:
    items = value if isinstance(value, list) else str(value or "").replace(",", "\n").split("\n")
    return [cleaned for item in items if (cleaned := text(item, limit))][:count]


class Scene(Tolerant):
    time: str = Field(default="", max_length=30)
    visual: str = Field(default="", max_length=400)
    voice: str = Field(default="", max_length=600)
    on_screen: str = Field(default="", max_length=150)


class Slide(Tolerant):
    headline: str = Field(default="", max_length=120)
    body: str = Field(default="", max_length=500)


class Draft(Tolerant):
    hook: str = Field(max_length=250)
    script: list[Scene] = Field(default_factory=list, max_length=30)
    slides: list[Slide] = Field(default_factory=list, max_length=12)
    caption: str = Field(default="", max_length=2200)
    hashtags: list[str] = Field(default_factory=list)
    cta: str = Field(default="", max_length=200)
    materials: list[int] = Field(default_factory=list)
    notes: str = Field(default="", max_length=1000)

    @field_validator("hashtags", mode="before")
    @classmethod
    def _hashtags(cls, value) -> list[str]:
        tags = [tag.replace(" ", "") for tag in _texts(value, 40, 30)]
        return [tag if tag.startswith("#") else f"#{tag}" for tag in tags]

    @field_validator("materials", mode="before")
    @classmethod
    def _materials(cls, value) -> list[int]:
        values = value if isinstance(value, list) else []
        return [int(item) for item in values if str(item).isdigit()][:10]


class Review(Tolerant):
    passed: bool
    score: int = 50
    summary: str = Field(default="", max_length=400)
    issues: list[str] = Field(default_factory=list)

    @field_validator("score", mode="before")
    @classmethod
    def _score(cls, value) -> int:
        return rating(value)

    @field_validator("issues", mode="before")
    @classmethod
    def _issues(cls, value) -> list[str]:
        return _texts(value, 500, 10)


DRAFT_SCHEMA = tool_schema(Draft)
REVIEW_SCHEMA = tool_schema(Review)


class ProductionError(AIError):
    """Szkic albo kontrola się nie udały; komunikat jest dla użytkownika."""


def settings_for(session: Session, brand_id: str) -> ProductionSettings:
    return session.get(ProductionSettings, brand_id) or ProductionSettings(brand_id=brand_id)


def items_of(session: Session, brand_id: str) -> list[ProductionItem]:
    query = select(ProductionItem).where(ProductionItem.brand_id == brand_id)
    items = list(session.exec(query.order_by(col(ProductionItem.updated_at).desc())).all())
    stale = [item for item in items if item.status == "generating" and is_stale(item.updated_at)]
    for item in stale:
        item.status, item.error = "failed", STOPPED
        session.add(item)
    if stale:
        session.commit()
        for item in items:
            session.refresh(item)
    return items


def waiting_topics(session: Session, brand_id: str) -> list[Topic]:
    """Tematy oznaczone „Do produkcji”, z których nie powstał jeszcze projekt."""
    used = select(ProductionItem.topic_id).where(ProductionItem.brand_id == brand_id,
                                                 col(ProductionItem.topic_id).is_not(None))
    query = select(Topic).where(Topic.brand_id == brand_id, Topic.status == "production",
                                col(Topic.id).not_in(used))
    return list(session.exec(query.order_by(col(Topic.created_at).desc())).all())


def approval_stats(session: Session, brand_id: str) -> dict:
    """Ile ostatnich zatwierdzonych materiałów przeszło bez poprawek: podstawa decyzji o akceptacji automatycznej."""
    query = select(ProductionItem).where(ProductionItem.brand_id == brand_id, ProductionItem.status == "approved")
    recent = session.exec(query.order_by(col(ProductionItem.updated_at).desc()).limit(STATS_WINDOW)).all()
    clean = sum(1 for item in recent if not item.feedback and not item.edited)
    return {"approved": len(recent), "without_changes": clean}


def author_for(session: Session, brand_id: str, format_key: str) -> str:
    """Scenarzysta pisze wideo, jeśli jest w zespole; w innym razie Copywriter (rdzeń zespołu)."""
    if format_key in VIDEO:
        member = session.exec(select(TeamMember).where(TeamMember.brand_id == brand_id,
                                                       TeamMember.agent_key == "scriptwriter")).first()
        if member and member.enabled:
            return "scriptwriter"
    return "copywriter"


def create(context: JobContext, brand_id: str, title: str, brief: str, format_key: str, platform: str,
           topic_id: int | None = None, segment_id: int | None = None, author: str = "") -> ProductionItem:
    """Bez wskazanego autora wybiera go Studio; wskazać można własnego agenta marki, który pisze szkice."""
    with Session(context.engine) as session:
        if author and author not in {member.agent_key for member in _own_agents(session, brand_id, "author")}:
            raise JobError("Ten agent nie pisze teraz szkiców. Wybierz innego autora.")
        author = author or author_for(session, brand_id, format_key)
        problem = llm.missing(session, context.box, brand_id, [author, *checkers(session, brand_id)])
        if problem:
            raise JobError(problem)
        costs.ensure_budget(session, brand_id)
        segment = session.get(AudienceSegment, segment_id) if segment_id else None
        if segment_id and (segment is None or segment.brand_id != brand_id):
            raise JobError("Nie ma takiego segmentu odbiorców.")
        item = ProductionItem(brand_id=brand_id, topic_id=topic_id, title=title, brief=brief, format=format_key,
                              platform=platform, author=author, segment_id=segment_id)
        session.add(item)
        session.commit()
        session.refresh(item)
    launch(context, generate, item.id)
    return item


def revise(context: JobContext, item: ProductionItem, feedback: str) -> None:
    """Poprawka według uwagi użytkownika; poprzedni szkic i uwaga trafiają do agenta."""
    with Session(context.engine) as session:
        stored = session.get(ProductionItem, item.id)
        if member_of(session, item.brand_id, stored.author) is None:  # własnego agenta usunięto po napisaniu szkicu
            stored.author = author_for(session, item.brand_id, stored.format)
        problem = llm.missing(session, context.box, item.brand_id, [stored.author, *checkers(session, item.brand_id)])
        if problem:
            raise JobError(problem)
        costs.ensure_budget(session, item.brand_id)
        stored.feedback = [*stored.feedback, feedback]
        stored.status, stored.error, stored.updated_at = "generating", "", now()
        session.add(stored)
        session.commit()
    launch(context, generate, item.id)


def _assets(session: Session, brand_id: str) -> str:
    assets = media.assets_of(session, brand_id)[:40]
    if not assets:
        return "Brak – materiał powstanie bez własnych nagrań i zdjęć."
    lines = []
    for asset in assets:
        line = f"- id {asset.id}: {media.KINDS[asset.kind]}, {asset.filename}"
        if asset.description:
            line += f" – {asset.description}"
        if asset.tags:
            line += " (tagi: " + ", ".join(asset.tags) + ")"
        lines.append(line)
    return "\n".join(lines)


PACING = {
    "short_video": (
        "Zwykły rytm krótkiego wideo, od którego pomysł może odejść: scena 1 to hak – najwyżej 1,5 s mówienia (do 8 słów): mocna teza, pytanie, liczba albo "
        "zaskoczenie, bez powitań i przedstawiania się; jej on_screen to skrót haka (do 6 słów). Kolejne sceny po 2–4 s "
        "(do 12 słów lektora), każda z on_screen (2–6 słów: hasło sceny, nie powtórzenie lektora). Całość 20–45 s, "
        "ostatnia scena z CTA."),
    "long_video": (
        "Zwykły rytm długiego wideo, od którego pomysł może odejść: pierwsze 5 s to hak (obietnica wartości filmu albo pytanie), bez długich powitań; "
        "on_screen tylko przy ważnych momentach (2–6 słów)."),
}


def draft_prompt(session: Session, item: ProductionItem, extra: list[str] | None = None) -> str:
    video = item.format in VIDEO
    shape = ("script: sceny po kolei (czas; co widać, czyli czynność i miejsce, a nie nastrój; co mówi lektor; "
             "tekst na ekranie). voice i on_screen mogą być puste, także w całej rolce, gdy pomysł obywa się bez słów; "
             f"slides zostaw puste. {PACING[item.format]}" if video else
             "slides: slajdy karuzeli albo jeden slajd grafiki, tyle, ile potrzebuje pomysł. headline to większy tekst na "
             "obrazie (do 8 słów), body mniejszy; każdy z nich może być pusty. script zostaw puste.")
    lines = [
        f"Przygotuj tekst materiału: {FORMAT_NAMES.get(item.format, item.format)} na {PLATFORM_NAMES.get(item.platform, item.platform)}.",
        f"Temat: {item.title}",
        f"Brief: {item.brief or 'brak dodatkowych wskazówek'}",
        *_facts(session, item),
        *_audience(session, item),
        direction.text(item),
        "Wykonaj ten pomysł do końca, zamiast go streszczać albo tłumaczyć. Forma, długość i rytm wynikają z niego. Szczegółów "
        "użyj tylko tam, gdzie pracują.",
        samples.text(session, item.brand_id, item.id),
        f"Wypełnij: hook (pierwsze zdanie albo, gdy nikt nie mówi, opis pierwszego kadru), {shape} caption (opis posta: dopowiada to, czego nie "
        "ma w materiale, zamiast go streszczać; pierwsze zdanie działa samo, bo resztę serwis zwija), hashtags, cta (jedna "
        "konkretna czynność, która wynika z treści; puste, gdy psułoby pomysł), notes (jak to nagrać albo zaprojektować: miejsce, światło, plan, "
        "rekwizyt).",
        "materials: id materiałów z biblioteki marki, które warto wykorzystać (tylko z listy poniżej).",
        f"Materiały marki:\n{_assets(session, item.brand_id)}",
    ]
    if item.feedback:
        lines += ["", "Poprzednia wersja:", _draft_text(item.content), "",
                  "Uwagi właściciela marki do uwzględnienia (najważniejsza ostatnia):",
                  *[f"- {note}" for note in item.feedback]]
    if item.review.get("issues") and item.feedback:
        lines.append("Uwagi kontroli do poprzedniej wersji: " + "; ".join(item.review["issues"]))
    return "\n".join([*lines, *(extra or [])])


def _facts(session: Session, item: ProductionItem) -> list[str]:
    """Źródła tematu z Amber Finder: autor opiera na nich fakty, zamiast je zgadywać."""
    topic = session.get(Topic, item.topic_id) if item.topic_id else None
    if topic is None or not topic.sources:
        return []
    listing = "; ".join(f"{source['publisher']}, „{source['title']}” ({source['date']})" for source in topic.sources)
    return [f"Źródła tematu: {listing}. Weryfikacja: {topic.verification}. {topic.verification_note}".strip(),
            "Faktów spoza briefu i weryfikacji nie dopisuj."]


def _audience(session: Session, item: ProductionItem) -> list[str]:
    """Persona, dla której powstaje materiał: agent pisze jej językiem i o jej problemach."""
    segment = session.get(AudienceSegment, item.segment_id) if item.segment_id else None
    if segment is None:
        return []
    return ["Piszesz dla tego segmentu odbiorców (dobierz hak, przykłady i język do tej osoby):",
            people.describe(segment)]


def _draft_text(content: dict) -> str:
    parts = [f"Hook: {content.get('hook', '')}"]
    parts += [f"[{s.get('time', '')}] Obraz: {s.get('visual', '')} | Głos: {s.get('voice', '')} | Napis: {s.get('on_screen', '')}"
              for s in content.get("script", [])]
    parts += [f"Slajd {i}: {s.get('headline', '')} – {s.get('body', '')}" for i, s in enumerate(content.get("slides", []), 1)]
    parts += [f"Opis: {content.get('caption', '')}", f"Hashtagi: {' '.join(content.get('hashtags', []))}",
              f"CTA: {content.get('cta', '')}"]
    return "\n".join(parts)


CHECKS = {
    "brand_guardian": "Oceń, czy materiał jest w charakterze marki i nie łamie jej zakazów, i czy "
                      "wykonuje swój pomysł do końca, zamiast wrócić do schematu: haczyk, wyjaśnienie, puenta. Pierwsza "
                      "sekunda albo zdanie ma dać powód, żeby zostać. Potem język: przeczytaj tekst na głos i zacytuj zdania, "
                      "których żywy człowiek z tej firmy by nie powiedział, bo są hasłem, złotą myślą, wymyślną metaforą albo "
                      "żartem zasłaniającym treść. Podaj prostszą wersję. Zdań osobistych, z wahaniem albo trochę nierównych "
                      "nie wygładzaj, a prostoty nie zgłaszaj jako błędu. Zgłoś też zdanie powtórzone na okładce, w materiale "
                      "i w opisie oraz hasło przejęte od innej marki. "
                      "Nietypowej formy, braku wyjaśnienia albo CTA nie zgłaszaj jako błędu, jeśli wynikają z pomysłu.",
    "quality_control": "Oceń ryzyka i wymogi: prawa do muzyki, zdjęć i wizerunku (szczególnie dzieci), oznaczenie "
                       "treści AI i współpracy reklamowej, twierdzenia i liczby bez źródła, długość i budowę "
                       "zgodne z formatem i serwisem.",
}
OWN_CHECK = "Oceń wyłącznie to, za co odpowiadasz w swojej roli i instrukcji. Resztę sprawdzają inni agenci."


def _own_agents(session: Session, brand_id: str, task: str) -> list[TeamMember]:
    query = select(TeamMember).where(TeamMember.brand_id == brand_id, TeamMember.task == task, TeamMember.enabled)
    return list(session.exec(query.order_by(col(TeamMember.id))).all())


def checkers(session: Session, brand_id: str) -> dict[str, str]:
    """Kto sprawdza każdy szkic: dwaj agenci rdzenia i własni agenci marki od kontroli. Klucz agenta i jego nazwa."""
    return {key: AGENTS_BY_KEY[key].name for key in CHECKS} | {
        member.agent_key: member.name for member in _own_agents(session, brand_id, "check")}


def review_prompt(item: ProductionItem, draft: Draft, scope: str, patterns: str) -> str:
    return f"""Sprawdź materiał przed publikacją: {FORMAT_NAMES.get(item.format, item.format)} na {PLATFORM_NAMES.get(item.platform, item.platform)}.
{scope}
passed=true tylko wtedy, gdy w Twoim zakresie materiał można opublikować bez zmian.
issues: konkretne poprawki w Twoim zakresie, każda z cytatem miejsca i gotową lepszą wersją (puste, gdy nie ma uwag).
score: 0–100 według skali ze standardu. summary: najpierw to, co najbardziej obniża ocenę.

{direction.text(item)}
{patterns}
Materiał:
{_draft_text(draft.model_dump())}"""


def combine(checks: list[dict]) -> dict:
    """Wynik kontroli: przechodzi tylko wtedy, gdy każdy agent kontroli przepuścił materiał bez uwag."""
    return {
        "passed": all(check["passed"] and not check["issues"] for check in checks),
        "score": min(check["score"] for check in checks),
        "issues": [issue for check in checks for issue in check["issues"]],
        "checks": checks,
    }


def generate(context: JobContext, item_id: int) -> None:
    with Session(context.engine) as session, context.http() as http:
        item = session.get(ProductionItem, item_id)
        brand = session.get(Brand, item.brand_id)
        link = f"/marka/{brand.id}/produkcja?widok=projekty&projekt={item.id}"
        try:
            mode = _collaboration(session, brand.id, item.author)
            writer, author_model = llm.brain_for(session, context.box, http, brand.id, item.author)
            direction.of(session, brand, item, item.author, writer)
            draft = _write(session, brand, item, writer)
            if mode == "author_reviewer":
                editor, editor_model = _editor(session, context, http, brand.id, item.author)
                notes = _critique(session, brand, item, draft, editor)
                draft = _write(session, brand, item, writer, _revision_lines(draft, notes))
                author_model = author_model if editor_model == author_model else f"{author_model} + {editor_model}"
            review = _checked(session, context, http, brand, item, draft)
            alternative = {}
            if mode == "two_proposals":
                other = _write(session, brand, item, writer, [
                    "", "To druga propozycja: zupełnie inny kąt niż pierwsza – inny hak, inna struktura, inne "
                    f"pierwsze zdanie. Pierwsza propozycja zaczynała się tak: „{draft.hook}”."])
                other_review = _checked(session, context, http, brand, item, other)
                first, second = (draft, review), (other, other_review)
                if _rank(other_review) > _rank(review):  # lepiej oceniona propozycja trafia na ekran jako pierwsza
                    first, second = second, first
                (draft, review), alternative = first, {"content": second[0].model_dump(), "review": second[1]}
        except AIError as error:
            if error.diagnostics:
                diagnostics.save(context.log_dir, "produkcja", error.diagnostics)
            item.status, item.error = "failed", f"{error} Szczegóły zapisano w folderze data/logs."
            notifications.notify(session, brand.id, "production", f"Szkic nie powstał: {item.title}", str(error),
                                 link, "error")
        else:
            # Zmiany projektu zapisujemy dopiero po pracy modeli, żeby baza nie była zajęta w jej trakcie.
            item.content, item.review, item.edited, item.author_model = draft.model_dump(), review, False, author_model
            item.alternative = alternative
            item.recordings = {}  # nowe sceny: wybrane nagrania mogły być do innych
            automatic = settings_for(session, brand.id).approval == "auto" and review["passed"]
            item.status, item.auto_approved = ("approved", True) if automatic else ("to_approve", False)
            title = f"Zatwierdzono automatycznie: {item.title}" if automatic else f"Szkic do akceptacji: {item.title}"
            scores = ", ".join(f"{check['name']} {check['score']}/100" for check in review["checks"])
            notifications.notify(session, brand.id, "production", title, f"Kontrola: {scores}.", link,
                                 "ok" if review["passed"] else "error")
        item.updated_at = now()
        session.add(item)
        session.commit()
        if item.status != "failed":
            graphics.recompose(session, context.data_dir, item)


def _collaboration(session: Session, brand_id: str, agent_key: str) -> str:
    member = member_of(session, brand_id, agent_key)
    return member.collaboration if member and member.collaboration in COLLABORATION else "single"


def _editor(session: Session, context: JobContext, http, brand_id: str, author: str) -> tuple[Brain, str]:
    """Recenzent szkicu: drugi dostawca, jeśli jest podłączony (świeże spojrzenie), inaczej ten sam model."""
    author_provider = llm.provider_for(session, context.box, brand_id, author)
    other = "openai" if author_provider == "anthropic" else "anthropic"
    secret = connected_secret(session, context.box, other)
    if secret is None:
        return llm.brain_for(session, context.box, http, brand_id, author)
    return (OpenAIClient(secret, http), "GPT") if other == "openai" else (ClaudeClient(secret, http), "Claude")


class Critique(Tolerant):
    notes: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("notes", mode="before")
    @classmethod
    def _notes(cls, value) -> list[str]:
        return _texts(value, 500, 8)


CRITIQUE_SCHEMA = tool_schema(Critique)


def _critique(session: Session, brand: Brand, item: ProductionItem, draft: Draft, editor: Brain) -> list[str]:
    system = system_prompt(session, brand, item.author)
    prompt = f"""Jesteś redaktorem prowadzącym. Przeczytaj szkic i wypisz najważniejsze konkretne poprawki (najwyżej 6):
czy myśl jest jasna za pierwszym razem, czy szkic wykonuje swój pomysł do końca, zdania, których nikt by nie powiedział na głos,
ogólniki, rytm i długość, głos marki, wymogi formatu
{FORMAT_NAMES.get(item.format, item.format)} na {PLATFORM_NAMES.get(item.platform, item.platform)}.
Każda poprawka: zacytowane miejsce, co w nim nie działa i gotowa nowa wersja, najwyżej dwa zdania.
Gdy szkic jest bardzo dobry, wypisz tylko drobiazgi. Nie poprawiaj go w stronę typowego posta i nie
wygładzaj zdań, które brzmią jak człowiek.

{direction.text(item)}

{samples.text(session, brand.id, item.id)}

Szkic:
{_draft_text(draft.model_dump())}"""
    try:
        critique, completion = editor.structured(system, prompt, "zapisz_uwagi", "Zapisuje uwagi redaktora.",
                                                 CRITIQUE_SCHEMA, Critique.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, item.author, "production_edit", error.completion)
        raise ProductionError(str(error), error.completion.text) from error
    usage.record(session, brand.id, item.author, "production_edit", completion)
    return critique.notes


def _revision_lines(draft: Draft, notes: list[str]) -> list[str]:
    return ["", "Twój pierwszy szkic:", _draft_text(draft.model_dump()), "",
            "Uwagi redaktora prowadzącego – popraw szkic według nich, zachowując to, co dobre:",
            *[f"- {note}" for note in notes or ["brak istotnych uwag: dopracuj szczegóły"]]]


def _checked(session: Session, context: JobContext, http, brand: Brand, item: ProductionItem, draft: Draft) -> dict:
    return combine([_review(session, brand, item, draft, *llm.brain_for(session, context.box, http, brand.id, agent),
                            agent, name) for agent, name in checkers(session, brand.id).items()])


def _rank(review: dict) -> tuple[bool, int]:
    return review["passed"], review["score"]


def swap_alternative(session: Session, data_dir, item: ProductionItem) -> None:
    """Druga propozycja zamienia się miejscami z bieżącą (z jej oceną); zatwierdzona wraca do akceptacji."""
    if not item.alternative:
        raise ProductionError("Ten projekt nie ma drugiej propozycji.")
    current = {"content": item.content, "review": item.review}
    item.content, item.review = item.alternative["content"], item.alternative["review"]
    item.recordings = {}
    item.alternative = current
    item.edited, item.auto_approved = False, False
    if item.status == "approved":
        item.status = "to_approve"
    item.updated_at = now()
    session.add(item)
    session.commit()
    graphics.recompose(session, data_dir, item)


def _write(session: Session, brand: Brand, item: ProductionItem, writer: Brain, extra: list[str] | None = None) -> Draft:
    system = system_prompt(session, brand, item.author)
    try:
        draft, completion = writer.structured(system, draft_prompt(session, item, extra), "zapisz_szkic",
                                              "Zapisuje tekst materiału.", DRAFT_SCHEMA, Draft.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, item.author, "production_draft", error.completion)
        raise ProductionError(str(error), error.completion.text) from error
    usage.record(session, brand.id, item.author, "production_draft", completion)
    known = {asset.id for asset in media.assets_of(session, brand.id)}
    draft.materials = [asset_id for asset_id in draft.materials if asset_id in known]
    return draft


def _review(session: Session, brand: Brand, item: ProductionItem, draft: Draft, reviewer: Brain, model: str,
            agent_key: str, name: str) -> dict:
    """Ocena jednego agenta kontroli. GPT może przy tym sprawdzić fakty w sieci (Claude ocenia bez wyszukiwania)."""
    system = system_prompt(session, brand, agent_key)
    scope = CHECKS.get(agent_key, OWN_CHECK)
    patterns = samples.text(session, brand.id, item.id) if agent_key == "brand_guardian" else ""
    try:
        review, completion = reviewer.structured(system, review_prompt(item, draft, scope, patterns), "zapisz_ocene",
                                                 "Zapisuje ocenę materiału.", REVIEW_SCHEMA, Review.model_validate,
                                                 web_search=agent_key == "quality_control")
    except StructuredError as error:
        usage.record(session, brand.id, agent_key, "production_review", error.completion)
        raise ProductionError(str(error), error.completion.text) from error
    usage.record(session, brand.id, agent_key, "production_review", completion)
    return {"agent": agent_key, "name": name, "model": model, **review.model_dump()}
