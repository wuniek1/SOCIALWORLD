"""Postęp marki w pięciu krokach procesu."""

from sqlmodel import Session, select

from studio.catalog.process import STEPS
from studio.models import Brand, Channel, ProductionItem, Publication, Topic


def progress_of(brand: Brand, watches_competition: bool, has_chosen_topic: bool, has_approved: bool,
                has_published: bool) -> list[dict]:
    result = []
    for step in STEPS:
        if step.key == "brand":
            state = "done" if brand.niche and brand.platforms and brand.formats else "todo"
        elif step.key == "analysis":
            state = "done" if watches_competition else "todo"
        elif step.key == "topics":
            state = "done" if has_chosen_topic else "todo"
        elif step.key == "production":
            state = "done" if has_approved else "todo"
        else:
            state = "done" if has_published else "todo"
        result.append({
            "key": step.key,
            "name": step.name,
            "summary": step.summary,
            "state": state,
        })
    return result


def brand_progress(session: Session, brand: Brand) -> list[dict]:
    def exists(query) -> bool:
        return session.exec(query).first() is not None

    return progress_of(
        brand,
        exists(select(Channel.id).where(Channel.brand_id == brand.id, Channel.role == "competitor")),
        exists(select(Topic.id).where(Topic.brand_id == brand.id, Topic.status.in_(("saved", "production")))),
        exists(select(ProductionItem.id).where(ProductionItem.brand_id == brand.id,
                                               ProductionItem.status == "approved")),
        exists(select(Publication.id).where(Publication.brand_id == brand.id, Publication.status == "published")),
    )
