"""Odbiorcy: segmenty i persony marki (propozycje Stratega, CSV, targetowanie reklam) oraz partnerzy i twórcy."""

from fastapi import APIRouter, HTTPException, Request, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlmodel import select

from studio.api.deps import BrandDep, SecretBoxDep, SessionDep
from studio.models import AudienceSegment, CompetitorCandidate, Partner
from studio.services import audiences, llm, partners
from studio.services.ai import AIError
from studio.services.audiences import AudienceError, SegmentIn
from studio.services.partners import PartnerError, PartnerIn

router = APIRouter(prefix="/api/brands/{brand_id}/audience", tags=["audience"])
MAX_CSV_BYTES = 1024 * 1024


def _segment(session, brand_id: str, segment_id: int) -> AudienceSegment:
    segment = session.get(AudienceSegment, segment_id)
    if segment is None or segment.brand_id != brand_id:
        raise HTTPException(404, "Nie ma takiego segmentu.")
    return segment


def _list(session, brand_id: str) -> list[dict]:
    return [{**segment.model_dump(), "targeting": audiences.targeting(segment)}
            for segment in audiences.segments_of(session, brand_id)]


@router.get("")
def segments(brand: BrandDep, session: SessionDep) -> list[dict]:
    return _list(session, brand.id)


@router.post("", status_code=status.HTTP_201_CREATED)
def create(data: SegmentIn, brand: BrandDep, session: SessionDep) -> list[dict]:
    try:
        audiences.create(session, brand.id, data)
    except AudienceError as error:
        raise HTTPException(422, str(error)) from error
    return _list(session, brand.id)


@router.put("/{segment_id}")
def update(segment_id: int, data: SegmentIn, brand: BrandDep, session: SessionDep) -> list[dict]:
    try:
        audiences.update(session, _segment(session, brand.id, segment_id), data)
    except AudienceError as error:
        raise HTTPException(422, str(error)) from error
    return _list(session, brand.id)


@router.post("/{segment_id}/accept")
def accept(segment_id: int, brand: BrandDep, session: SessionDep) -> list[dict]:
    segment = _segment(session, brand.id, segment_id)
    segment.status = "active"
    session.add(segment)
    session.commit()
    return _list(session, brand.id)


@router.delete("/{segment_id}")
def remove(segment_id: int, brand: BrandDep, session: SessionDep) -> list[dict]:
    audiences.remove(session, _segment(session, brand.id, segment_id))
    return _list(session, brand.id)


@router.post("/propose")
def propose(brand: BrandDep, session: SessionDep, request: Request, box: SecretBoxDep) -> list[dict]:
    """Strateg proponuje segmenty z Brand DNA i danych z Analizy; trafiają jako propozycje do akceptacji."""
    problem = llm.missing(session, box, brand.id, ["strategist"])
    if problem:
        raise HTTPException(409, problem)
    try:
        with request.app.state.http() as http:
            strategist, _ = llm.brain_for(session, box, http, brand.id, "strategist")
            audiences.propose(session, brand, strategist)
    except AudienceError as error:
        raise HTTPException(409, str(error)) from error
    except AIError as error:
        raise HTTPException(422, str(error)) from error
    return _list(session, brand.id)


@router.post("/import")
async def import_csv(file: UploadFile, brand: BrandDep, session: SessionDep) -> dict:
    content = await file.read(MAX_CSV_BYTES + 1)
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(422, "Plik jest za duży (najwyżej 1 MB).")
    try:
        added, notes = audiences.import_csv(session, brand.id, content)
    except AudienceError as error:
        raise HTTPException(422, str(error)) from error
    return {"added": added, "notes": notes, "segments": _list(session, brand.id)}


@router.get("/export.csv")
def export_csv(brand: BrandDep, session: SessionDep) -> Response:
    content = audiences.export_csv(audiences.segments_of(session, brand.id, include_proposed=False))
    return Response("\ufeff" + content, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="segmenty.csv"'})


# --- partnerzy i twórcy -------------------------------------------------------------------------------------


class CandidatesIn(BaseModel):
    candidate_ids: list[int] = Field(min_length=1, max_length=50)


def _partner(session, brand_id: str, partner_id: int) -> Partner:
    partner = session.get(Partner, partner_id)
    if partner is None or partner.brand_id != brand_id:
        raise HTTPException(404, "Nie ma takiego partnera.")
    return partner


def _partners(session, brand_id: str) -> dict:
    taken = {p.url for p in partners.partners_of(session, brand_id) if p.url}
    candidates = session.exec(select(CompetitorCandidate).where(CompetitorCandidate.brand_id == brand_id)
                              .order_by(CompetitorCandidate.rank)).all()
    return {"partners": partners.partners_of(session, brand_id), "stages": partners.STAGES, "kinds": partners.KINDS,
            "candidates": [{"id": c.id, "title": c.title, "platform": c.platform, "followers": c.followers,
                            "url": c.url, "thumbnail_url": c.thumbnail_url, "reason": c.reason}
                           for c in candidates if c.url not in taken][:20]}


@router.get("/partners")
def partners_list(brand: BrandDep, session: SessionDep) -> dict:
    return _partners(session, brand.id)


@router.post("/partners", status_code=status.HTTP_201_CREATED)
def partner_create(data: PartnerIn, brand: BrandDep, session: SessionDep) -> dict:
    partners.save(session, brand.id, data)
    return _partners(session, brand.id)


@router.put("/partners/{partner_id}")
def partner_update(partner_id: int, data: PartnerIn, brand: BrandDep, session: SessionDep) -> dict:
    partners.save(session, brand.id, data, _partner(session, brand.id, partner_id))
    return _partners(session, brand.id)


@router.delete("/partners/{partner_id}")
def partner_delete(partner_id: int, brand: BrandDep, session: SessionDep) -> dict:
    session.delete(_partner(session, brand.id, partner_id))
    session.commit()
    return _partners(session, brand.id)


@router.post("/partners/from-candidates")
def partners_from_candidates(data: CandidatesIn, brand: BrandDep, session: SessionDep) -> dict:
    partners.from_candidates(session, brand.id, data.candidate_ids)
    return _partners(session, brand.id)


@router.post("/partners/{partner_id}/assess")
def partner_assess(partner_id: int, brand: BrandDep, session: SessionDep, request: Request,
                   box: SecretBoxDep) -> dict:
    """Strateg ocenia dopasowanie partnera do marki i segmentów oraz proponuje formy współpracy."""
    partner = _partner(session, brand.id, partner_id)
    problem = llm.missing(session, box, brand.id, ["strategist"])
    if problem:
        raise HTTPException(409, problem)
    try:
        with request.app.state.http() as http:
            strategist, _ = llm.brain_for(session, box, http, brand.id, "strategist")
            partners.assess(session, brand, partner, strategist)
    except AIError as error:
        raise HTTPException(422, str(error)) from error
    return _partners(session, brand.id)


@router.post("/partners/import")
async def partners_import(file: UploadFile, brand: BrandDep, session: SessionDep) -> dict:
    content = await file.read(MAX_CSV_BYTES + 1)
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(422, "Plik jest za duży (najwyżej 1 MB).")
    try:
        added, notes = partners.import_csv(session, brand.id, content)
    except PartnerError as error:
        raise HTTPException(422, str(error)) from error
    return {"added": added, "notes": notes, **_partners(session, brand.id)}


@router.get("/partners/export.csv")
def partners_export(brand: BrandDep, session: SessionDep) -> Response:
    content = partners.export_csv(partners.partners_of(session, brand.id))
    return Response("\ufeff" + content, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="partnerzy.csv"'})
