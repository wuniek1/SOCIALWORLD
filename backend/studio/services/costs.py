"""Koszty: przeliczenie zapisanego zużycia na USD, podsumowanie miesiąca i budżety marek."""

from collections import defaultdict
from datetime import datetime

from sqlmodel import Session, select

from studio.catalog.first_wave import NAME as FIRST_WAVE
from studio.catalog.prices import PER_UNIT, PRICES, PRICES_BY_KEY
from studio.models import Brand, BrandBudget, BrandDraft, BrandGuide, LogoProject, PriceOverride, Usage

WARN_AT = 0.8
PURPOSES = {
    "discovery": "Wyszukiwanie konkurencji",
    "analysis_research": "Raport: research",
    "analysis_report": "Raport: formularz",
    "topics_research": "Tematy: research",
    "topics_form": "Tematy: formularz",
    "topics_verification": "Tematy: weryfikacja GPT",
    "sync": "Odświeżanie danych kont",
    "channel_add": "Dodawanie kanałów",
    "brand_storytelling": "Marka: sposób opowiadania",
    "production_direction": "Produkcja: pomysł na materiał",
    "production_draft": "Produkcja: szkic",
    "production_edit": "Produkcja: redakcja (autor i recenzent)",
    "production_review": "Produkcja: kontrola",
    "production_art": "Grafiki: opisy obrazów",
    "prompt_check": "Grafiki i wideo: kontrola promptów",
    "production_image": "Grafiki: obrazy",
    "image_motion": "Grafiki: żywe tło",
    "first_wave_research": f"{FIRST_WAVE}: research",
    "first_wave_directions": f"{FIRST_WAVE}: kierunki i nazwy",
    "first_wave_names": f"{FIRST_WAVE}: nowe nazwy",
    "first_wave_crew": f"{FIRST_WAVE}: Załoga i skille",
    "guide_read": "Materiały marki: odczyt",
    "logo_marks": "Logo: projekty znaków",
    "logo_image": "Logo: obrazy znaków",
    "logo_refine": "Logo: poprawki znaku",
    "design_proposal": "Branding: propozycja stylu",
    "publishing_insights": "Publikacja: wnioski z wyników",
    "audience_proposal": "Odbiorcy: propozycje segmentów",
    "partner_fit": "Odbiorcy: ocena partnerów",
    "ster_plan": "Ster: plan dla Załogi",
    "video_plan": "Wideo: plan ujęć",
    "video_frame": "Wideo: kadry w stylu marki",
    "visual_review": "Ocena wizualna (GPT)",
    "video_voice": "Wideo: lektor",
    "voice_preview": "Branding: próbka lektora",
    "video_clip": "Wideo: klipy AI",
    "video_music": "Wideo: muzyka",
}
PROVIDERS = {"anthropic": "Claude", "openai": "OpenAI", "apify": "Apify", "youtube": "YouTube",
             "higgsfield": "Higgsfield", "elevenlabs": "ElevenLabs", "recraft": "Recraft"}


class BudgetExceeded(Exception):
    """Miesięczny budżet marki jest wyczerpany."""


def price_table(session: Session) -> dict[str, float]:
    """Cena za jedną jednostkę (token, wyszukiwanie, wynik): domyślna albo nadpisana przez użytkownika."""
    overrides = {row.key: row.value for row in session.exec(select(PriceOverride)).all()}
    return {price.key: overrides.get(price.key, price.usd) / PER_UNIT[price.unit] for price in PRICES}


def cost(usage: Usage, prices: dict[str, float]) -> float:
    """Koszt zapisu zużycia. usd to kwota podana przez dostawcę za zlecenie (Higgsfield)."""
    if usage.provider in {"apify", "elevenlabs"}:
        return usage.usd + usage.units * prices.get(f"{usage.provider}:{usage.model}", 0.0)
    input_price = prices.get(f"{usage.model}:input", 0.0)
    return (usage.usd + usage.input_tokens * input_price
            + usage.output_tokens * prices.get(f"{usage.model}:output", 0.0)
            + usage.cache_read_tokens * prices.get(f"{usage.model}:cache_read", input_price * 0.1)
            + usage.cache_write_tokens * prices.get(f"{usage.model}:cache_write", input_price * 1.25)
            + usage.web_searches * prices.get(f"{usage.provider}:web_search", 0.0))


def _month_bounds(month: str) -> tuple[datetime, datetime]:
    start = datetime.strptime(month, "%Y-%m").astimezone()
    end = start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)
    return start, end


def current_month() -> str:
    return datetime.now().astimezone().strftime("%Y-%m")


def _usage(session: Session, month: str, brand_id: str | None = None) -> list[Usage]:
    start, end = _month_bounds(month)
    query = select(Usage).where(Usage.created_at >= start, Usage.created_at < end)
    if brand_id:
        query = query.where(Usage.brand_id == brand_id)
    rows = list(session.exec(query).all())
    return rows if brand_id else rows + [row for row in _drafts(session) if start <= row.created_at < end]


def _drafts(session: Session) -> list[Usage]:
    """Zużycie szkiców marek, które jeszcze nie powstały (albo zostały porzucone): koszt był, marki nie ma."""
    guides = [Usage.model_validate(row) for guide in session.exec(select(BrandGuide)).all() for row in guide.usage]
    return guides + [row for draft in session.exec(select(BrandDraft)).all() for row in draft_usage(session, draft)]


def draft_usage(session: Session, draft: BrandDraft) -> list[Usage]:
    """Zużycie szkicu razem z jego kreatorem logo."""
    logos = session.exec(select(LogoProject).where(LogoProject.draft_id == draft.id)).all()
    return [Usage.model_validate(row) for row in [*draft.usage, *(row for logo in logos for row in logo.usage)]]


def spent(session: Session, brand_id: str, month: str | None = None) -> float:
    prices = price_table(session)
    return sum(cost(row, prices) for row in _usage(session, month or current_month(), brand_id))


def budget_of(session: Session, brand_id: str) -> float | None:
    row = session.get(BrandBudget, brand_id)
    return row.monthly_usd if row else None


def ensure_budget(session: Session, brand_id: str) -> None:
    """Zatrzymuje kosztowną akcję, gdy marka wyczerpała miesięczny budżet."""
    limit = budget_of(session, brand_id)
    if limit is None:
        return
    used = spent(session, brand_id)
    if used >= limit:
        raise BudgetExceeded(f"Miesięczny budżet marki jest wyczerpany ({_usd(used)} z {_usd(limit)} USD). "
                             "Zwiększ go na ekranie Koszty albo poczekaj do nowego miesiąca.")


def _usd(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


def summary(session: Session, month: str) -> dict:
    prices = price_table(session)
    rows = _usage(session, month)
    by_brand: dict[str, float] = defaultdict(float)
    by_provider: dict[str, float] = defaultdict(float)
    by_purpose: dict[str, float] = defaultdict(float)
    youtube_units: dict[str, int] = defaultdict(int)
    for row in rows:
        value = cost(row, prices)
        by_brand[row.brand_id] += value
        by_provider[row.provider] += value
        by_purpose[row.purpose] += value
        if row.provider == "youtube":
            youtube_units[row.created_at.astimezone().date().isoformat()] += row.units

    brands = []
    for brand in session.exec(select(Brand).order_by(Brand.created_at)).all():
        limit = budget_of(session, brand.id)
        used = by_brand.get(brand.id, 0.0)
        brands.append({"id": brand.id, "name": brand.name, "spent": round(used, 4), "budget": limit,
                       "state": _state(used, limit)})
    return {
        "month": month,
        "total": round(sum(by_brand.values()), 4),
        "brands": brands,
        "providers": [{"key": k, "name": PROVIDERS.get(k, k), "spent": round(v, 4)}
                      for k, v in sorted(by_provider.items(), key=lambda item: -item[1])],
        "purposes": [{"key": k, "name": PURPOSES.get(k, k), "spent": round(v, 4)}
                     for k, v in sorted(by_purpose.items(), key=lambda item: -item[1])],
        "youtube_units_today": youtube_units.get(datetime.now().astimezone().date().isoformat(), 0),
    }


def _state(used: float, limit: float | None) -> str:
    if limit is None:
        return "no_limit"
    if used >= limit:
        return "exceeded"
    return "warning" if used >= limit * WARN_AT else "ok"


def prices_view(session: Session) -> list[dict]:
    overrides = {row.key: row.value for row in session.exec(select(PriceOverride)).all()}
    return [{"key": p.key, "label": p.label, "unit": p.unit, "default": p.usd, "usd": overrides.get(p.key, p.usd),
             "changed": p.key in overrides} for p in PRICES]


def set_price(session: Session, key: str, value: float | None) -> None:
    if key not in PRICES_BY_KEY:
        raise KeyError(key)
    row = session.get(PriceOverride, key)
    if value is None or value == PRICES_BY_KEY[key].usd:
        if row:
            session.delete(row)
        return
    row = row or PriceOverride(key=key, value=value)
    row.value = value
    session.add(row)
