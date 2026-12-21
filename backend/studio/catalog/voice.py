"""Ustawienia lektora ElevenLabs przy marce: gotowe charaktery głosu i ich dostrojenie."""

from pydantic import BaseModel, Field


class VoiceSettings(BaseModel):
    """Pola jak w voice_settings ElevenLabs; zakresy i wartości domyślne z ich dokumentacji."""

    stability: float = Field(default=0.5, ge=0, le=1)  # wyżej: równiej, niżej: więcej emocji
    similarity_boost: float = Field(default=0.75, ge=0, le=1)  # wierność oryginalnemu głosowi
    style: float = Field(default=0.0, ge=0, le=1)  # podkreślenie stylu mówcy (ekspresja)
    speed: float = Field(default=1.0, ge=0.7, le=1.2)
    use_speaker_boost: bool = True


VOICE_PRESETS: dict[str, tuple[str, str, VoiceSettings]] = {
    "natural": ("Naturalny", "Równy, wiarygodny głos do poradników i edukacji.", VoiceSettings()),
    "expressive": ("Ekspresyjny", "Więcej emocji i zmian tonu: historie, opinie.",
                   VoiceSettings(stability=0.32, style=0.45, speed=1.05)),
    "energetic": ("Energiczny", "Szybciej i z energią: krótkie, dynamiczne rolki.",
                  VoiceSettings(stability=0.35, style=0.6, speed=1.12)),
    "calm": ("Spokojny", "Wolniej i łagodnie: lifestyle, wellness, rytuały.",
             VoiceSettings(stability=0.7, style=0.1, speed=0.94)),
}
