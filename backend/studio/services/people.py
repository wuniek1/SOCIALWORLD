"""Ludzie, do których mówi marka: zatwierdzone segmenty z Harbor jako materiał dla agentów."""

from sqlmodel import Session, col, select

from studio.models import AudienceSegment

MAIN = 2  # tylu najważniejszych odbiorców zna każdy agent marki
LABELS = {
    "genders": "Płeć", "locations": "Lokalizacje", "interests": "Zainteresowania", "pains": "Problemy i obawy",
    "motivations": "Motywacje", "platforms": "Serwisy", "angles": "Jak do nich mówić", "exclusions": "Wykluczenia",
}


def segments_of(session: Session, brand_id: str, include_proposed: bool = True) -> list[AudienceSegment]:
    statuses = ("active", "proposed") if include_proposed else ("active",)
    return list(session.exec(select(AudienceSegment).where(AudienceSegment.brand_id == brand_id,
                                                           col(AudienceSegment.status).in_(statuses))
                             .order_by(col(AudienceSegment.priority), col(AudienceSegment.id))).all())


def main_of(session: Session, brand_id: str) -> list[AudienceSegment]:
    return segments_of(session, brand_id, include_proposed=False)[:MAIN]


def describe(segment: AudienceSegment) -> str:
    """Opis segmentu dla agentów piszących treści."""
    lines = [f"Odbiorca: {segment.name}. {segment.persona}".strip()]
    if segment.age_min or segment.age_max:
        lines.append(f"Wiek: {segment.age_min or '?'}–{segment.age_max or '?'}.")
    for field in ("genders", "locations", "interests", "pains", "motivations", "angles"):
        values = getattr(segment, field)
        if values:
            lines.append(f"{LABELS[field]}: {', '.join(values)}.")
    return "\n".join(lines)
