"""Koszty: podsumowanie miesiąca, cennik i budżety marek."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from studio.api.deps import BrandDep, SessionDep
from studio.catalog.prices import CHECKED_ON
from studio.models import BrandBudget
from studio.services import costs

router = APIRouter(prefix="/api", tags=["costs"])


class PriceIn(BaseModel):
    usd: float | None = Field(default=None, ge=0, le=10_000)


class BudgetIn(BaseModel):
    monthly_usd: float | None = Field(default=None, ge=0, le=100_000)


@router.get("/costs")
def month_summary(session: SessionDep, month: str = Query(default="", pattern=r"^(\d{4}-\d{2})?$")) -> dict:
    return costs.summary(session, month or costs.current_month())


@router.get("/costs/prices")
def prices(session: SessionDep) -> dict:
    return {"checked_on": CHECKED_ON, "prices": costs.prices_view(session)}


@router.put("/costs/prices/{key}")
def set_price(key: str, data: PriceIn, session: SessionDep) -> dict:
    try:
        costs.set_price(session, key, data.usd)
    except KeyError as error:
        raise HTTPException(404, "Nie ma takiej pozycji w cenniku.") from error
    session.commit()
    return {"checked_on": CHECKED_ON, "prices": costs.prices_view(session)}


@router.put("/brands/{brand_id}/budget")
def set_budget(data: BudgetIn, brand: BrandDep, session: SessionDep) -> dict:
    row = session.get(BrandBudget, brand.id) or BrandBudget(brand_id=brand.id)
    row.monthly_usd = data.monthly_usd
    session.add(row)
    session.commit()
    return {"brand_id": brand.id, "monthly_usd": row.monthly_usd}
