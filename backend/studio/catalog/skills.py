"""Katalog skilli, czyli gotowych umiejętności, które można włączyć agentowi."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Skill:
    key: str
    name: str
    summary: str
    agents: tuple[str, ...]
    instructions: str = ""


SKILLS: tuple[Skill, ...] = (
    Skill("hook_3s", "Hak w 3 sekundy", "Pierwsze zdanie i kadr, które zatrzymują przewijanie.",
          ("scriptwriter", "copywriter", "creative_director"),
          "Pierwsze zdanie i pierwszy kadr muszą zatrzymać przewijanie w 3 sekundy: pytanie, zaskakujący fakt albo obietnica konkretnej korzyści."),
    Skill("cta", "Wezwanie do działania", "Jedno jasne CTA dopasowane do celu materiału.",
          ("copywriter", "publisher"),
          "Zakończ jednym jasnym wezwaniem do działania dopasowanym do celu: zapisz, udostępnij, skomentuj albo wejdź w link."),
    Skill("carousel_edu", "Karuzela edukacyjna", "Wiedza podana w 5–8 slajdach z puentą na końcu.",
          ("graphic_designer", "copywriter"),
          "Gdy materiał uczy i pomysł nie narzuca innej budowy, ułóż wiedzę w 5–8 slajdów: okładka z obietnicą, po jednym kroku na slajd, puenta i wezwanie do zapisania."),
    Skill("viral_score", "Ocena potencjału viralowego", "Wynik 0–100 z uzasadnieniem dla każdego tematu.",
          ("trend_analyst",),
          "Oceń potencjał każdego tematu w skali 0–100: tempo wzrostu w niszy, zaangażowanie, obecność w kilku serwisach i dopasowanie do marki. Podaj uzasadnienie w jednym zdaniu."),
    Skill("storytelling", "Opowieść w trzech aktach", "Problem, zwrot akcji, rozwiązanie.",
          ("scriptwriter", "creative_director"),
          "Prowadź opowieść w trzech aktach: problem odbiorcy, zwrot akcji, rozwiązanie z udziałem marki."),
    Skill("voiceover", "Lektor", "Nagranie lektorskie z tekstu w głosie marki.",
          ("sound_designer",),
          "Tekst lektora pisz do mówienia: krótkie zdania, naturalne pauzy, bez skrótów i nawiasów."),
    Skill("music", "Muzyka i efekty", "Podkład i efekty dźwiękowe z biblioteki licencyjnej.",
          ("sound_designer",),
          "Dobieraj muzykę i efekty z biblioteki licencyjnej, tempo dopasowane do montażu, muzyka nie zagłusza lektora."),
    Skill("subtitles", "Napisy", "Napisy w bezpiecznej strefie platformy, wgrane lub jako SRT.",
          ("editor",),
          "Napisy w bezpiecznej strefie platformy, najwyżej dwie linie, duże litery, pełna zgodność z lektorem."),
    Skill("thumbnail", "Miniatura YouTube", "Miniatura 1280×720 z czytelnym tekstem do 4 słów.",
          ("graphic_designer", "art_director"),
          "Miniatura 1280×720: jeden wyraźny motyw, kontrast, tekst do 4 słów czytelny na telefonie."),
    Skill("rights_check", "Kontrola praw", "Licencje muzyki i wizerunku, oznaczenie treści AI i reklam.",
          ("quality_control",),
          "Sprawdź licencje muzyki i materiałów, zgody na wizerunek, oznaczenie treści generowanych przez AI i oznaczenie współpracy reklamowej."),
    Skill("hashtags", "Hashtagi i słowa kluczowe", "Zestaw dopasowany do platformy i niszy.",
          ("publisher", "trend_analyst"),
          "Dobierz 3–8 hashtagów i słów kluczowych: mieszanka niszowych i popularnych, w języku publikacji."),
)

SKILLS_BY_KEY = {skill.key: skill for skill in SKILLS}
