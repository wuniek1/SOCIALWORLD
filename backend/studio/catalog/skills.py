"""Katalog skilli, czyli gotowych umiejętności, które można włączyć agentowi."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Skill:
    key: str
    name: str
    summary: str
    agents: tuple[str, ...]


SKILLS: tuple[Skill, ...] = (
    Skill("hook_3s", "Hak w 3 sekundy", "Pierwsze zdanie i kadr, które zatrzymują przewijanie.",
          ("scriptwriter", "copywriter", "creative_director")),
    Skill("cta", "Wezwanie do działania", "Jedno jasne CTA dopasowane do celu materiału.",
          ("copywriter", "publisher")),
    Skill("carousel_edu", "Karuzela edukacyjna", "Wiedza podana w 5–8 slajdach z puentą na końcu.",
          ("graphic_designer", "copywriter")),
    Skill("viral_score", "Ocena potencjału viralowego", "Wynik 0–100 z uzasadnieniem dla każdego tematu.",
          ("trend_analyst",)),
    Skill("storytelling", "Opowieść w trzech aktach", "Problem, zwrot akcji, rozwiązanie.",
          ("scriptwriter", "creative_director")),
    Skill("voiceover", "Lektor", "Nagranie lektorskie z tekstu w głosie marki.",
          ("sound_designer",)),
    Skill("music", "Muzyka i efekty", "Podkład i efekty dźwiękowe z biblioteki licencyjnej.",
          ("sound_designer",)),
    Skill("subtitles", "Napisy", "Napisy w bezpiecznej strefie platformy, wgrane lub jako SRT.",
          ("editor",)),
    Skill("thumbnail", "Miniatura YouTube", "Miniatura 1280×720 z czytelnym tekstem do 4 słów.",
          ("graphic_designer", "art_director")),
    Skill("rights_check", "Kontrola praw", "Licencje muzyki i wizerunku, oznaczenie treści AI i reklam.",
          ("quality_control",)),
    Skill("hashtags", "Hashtagi i słowa kluczowe", "Zestaw dopasowany do platformy i niszy.",
          ("publisher", "trend_analyst")),
)

SKILLS_BY_KEY = {skill.key: skill for skill in SKILLS}
