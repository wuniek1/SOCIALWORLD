"""Propozycja stylu marki od Grafika: układ grafik, napisy, animacja i dostrojenie, z uzasadnieniem.

Propozycja niczego nie zmienia sama: użytkownik ją przegląda i zatwierdza w Brandingu.
"""

from pydantic import Field, field_validator
from sqlmodel import Session

from studio.catalog.design import Tuning
from studio.catalog.layouts import LAYOUTS
from studio.models import AudienceSegment, Brand
from studio.services import audiences, branding, costs, usage
from studio.services.ai import StructuredError, Tolerant, tool_schema
from studio.services.llm import Brain
from studio.services.montage import CAPTION_STYLES
from studio.services.motion import MOTION_STYLES
from studio.services.prompts import system_prompt


class StyleKeys(Tolerant):
    """Wybór układu grafik, napisów i animacji od modelu, sprawdzony z katalogiem stylów."""

    graphic_layout: str
    caption_style: str
    motion_style: str

    @field_validator("graphic_layout", "caption_style", "motion_style", mode="before")
    @classmethod
    def _key(cls, value):
        return str(value or "").strip().lower()

    @field_validator("graphic_layout")
    @classmethod
    def _layout(cls, value: str) -> str:
        if value not in LAYOUTS:
            raise ValueError(f"wybierz jeden z układów: {', '.join(LAYOUTS)}")
        return value

    @field_validator("caption_style")
    @classmethod
    def _caption(cls, value: str) -> str:
        if value not in CAPTION_STYLES:
            raise ValueError(f"wybierz jeden ze stylów napisów: {', '.join(CAPTION_STYLES)}")
        return value

    @field_validator("motion_style")
    @classmethod
    def _motion(cls, value: str) -> str:
        if value not in MOTION_STYLES:
            raise ValueError(f"wybierz jedną z animacji: {', '.join(MOTION_STYLES)}")
        return value


class ProposalForm(StyleKeys):
    tuning: dict = Field(default_factory=dict)
    reason: str = Field(min_length=3, max_length=800)


SCHEMA = tool_schema(ProposalForm)


def _clamped(data: dict) -> Tuning:
    """Dostrojenie od modelu w dozwolonych granicach: liczby poza zakresem przycinamy, złe wartości pomijamy."""
    values = {}
    for name, field in Tuning.model_fields.items():
        if name not in data:
            continue
        value = data[name]
        if field.annotation is float:
            try:
                low = next(m.ge for m in field.metadata if hasattr(m, "ge"))
                high = next(m.le for m in field.metadata if hasattr(m, "le"))
                values[name] = round(min(max(float(value), low), high), 2)
            except (TypeError, ValueError, StopIteration):
                continue
        elif value in ("auto", "upper", "normal"):
            values[name] = value
    return Tuning.model_validate(values)


def _options(items: dict) -> str:
    return "\n".join(f"- {key}: {item.label} – {item.description}" for key, item in items.items())


def style_options() -> str:
    return f"""Układ grafik (graphic_layout):
{_options(LAYOUTS)}

Napisy w rolkach (caption_style):
{_options(CAPTION_STYLES)}

Animacja grafik (motion_style):
{_options(MOTION_STYLES)}"""


def prompt(brand: Brand, note: str, segments: list[AudienceSegment]) -> str:
    colors = ", ".join(f"{name} {value}" for name, value in brand.colors.items()) or "brak"
    people = "\n\n".join(map(audiences.describe, segments)) or "brak segmentów"
    return f"""Zaproponuj styl wizualny materiałów marki „{brand.name}” tak, żeby pasował do jej Brand DNA, tonu,
odbiorców i serwisów ({', '.join(brand.platforms) or 'brak'}). Kolory: {colors}. Opis stylu: {note or 'brak'}.

Główni odbiorcy:
{people}

Zacznij od charakteru marki zapisanego parą z granicą („odważna, ale bez krzyku”) i sprawdź każdy styl z listy pod tym
kątem: czy go wyraża, czy nie przekracza granicy, czy odróżnia markę od typowych profili w jej kategorii i czy tekst
da się przeczytać na telefonie w ruchu. Układ, napisy i animacja mają mówić jednym głosem.

{style_options()}

Dostrojenie (tuning), tylko gdy różni się od domyślnego 1.0 / auto:
- text_scale 0.8–1.3: wielkość nagłówków grafik; headline_case: auto | upper | normal;
- shade 0.5–1.4: siła przyciemnienia tła i krycia pola z tekstem;
- caption_scale 0.8–1.3: wielkość napisów w rolkach; caption_case: auto | upper | normal;
- motion_speed 0.6–1.6: tempo animacji grafik.
reason: 2–4 zdania po polsku: para charakteru, z czego w marce wynika każdy wybór i co ten zestaw poświęca."""


def propose(session: Session, brand: Brand, designer: Brain, model: str) -> dict:
    costs.ensure_budget(session, brand.id)
    kit = branding.kit_of(session, brand.id)
    try:
        form, completion = designer.structured(system_prompt(session, brand, "graphic_designer"),
                                               prompt(brand, kit.style_note, audiences.segments_of(
                                                   session, brand.id, include_proposed=False)[:2]), "zapisz_styl_marki",
                                               "Zapisuje proponowany styl wizualny marki.", SCHEMA,
                                               ProposalForm.model_validate)
    except StructuredError as error:
        usage.record(session, brand.id, "graphic_designer", "design_proposal", error.completion)
        raise
    usage.record(session, brand.id, "graphic_designer", "design_proposal", completion)
    return {"graphic_layout": form.graphic_layout, "caption_style": form.caption_style,
            "motion_style": form.motion_style, "tuning": _clamped(form.tuning).model_dump(), "reason": form.reason,
            "model": model}
