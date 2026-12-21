"""Dostrojenie stylów marki: drobne zmiany wybranego układu grafik, napisów i animacji, wspólne dla materiałów."""

from typing import Literal

from pydantic import BaseModel, Field

Case = Literal["auto", "upper", "normal"]  # auto: tak jak w wybranym stylu


class Tuning(BaseModel):
    text_scale: float = Field(default=1.0, ge=0.8, le=1.3)  # wielkość nagłówka w grafikach
    headline_case: Case = "auto"
    shade: float = Field(default=1.0, ge=0.5, le=1.4)  # siła przyciemnienia tła i krycia pola z tekstem
    caption_scale: float = Field(default=1.0, ge=0.8, le=1.3)  # wielkość napisów w rolkach
    caption_case: Case = "auto"
    motion_speed: float = Field(default=1.0, ge=0.6, le=1.6)  # tempo animacji grafik
    screen_text: bool = True  # tekst na ekranie scen rolki (hasło u góry kadru, hak w pierwszej scenie)
    punch_cuts: bool = True  # cięcia z przybliżeniem w dłuższych scenach rolki


def uppercase(case: Case, default: bool) -> bool:
    return default if case == "auto" else case == "upper"
