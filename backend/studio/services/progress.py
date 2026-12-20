"""Postęp marki w pięciu krokach procesu."""

from studio.catalog.process import STEPS
from studio.models import Brand

PLANNED_IN = {
    "topics": "0.8.4",
    "production": "0.9.0",
    "publishing": "0.9.2",
}


def progress_of(brand: Brand, has_own_channel: bool) -> list[dict]:
    result = []
    for step in STEPS:
        if step.key == "brand":
            state = "done" if brand.niche and brand.platforms and brand.formats else "todo"
        elif step.key == "analysis":
            state = "done" if has_own_channel else "todo"
        else:
            state = "planned"
        result.append({
            "key": step.key,
            "name": step.name,
            "summary": step.summary,
            "state": state,
            "planned_in": PLANNED_IN.get(step.key),
        })
    return result
