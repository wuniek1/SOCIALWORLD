"""Postęp marki w pięciu krokach procesu."""

from studio.catalog.process import STEPS
from studio.models import Brand

PLANNED_IN = {
    "production": "następny krok",
    "publishing": "w planie",
}


def progress_of(brand: Brand, watches_competition: bool, has_chosen_topic: bool) -> list[dict]:
    result = []
    for step in STEPS:
        if step.key == "brand":
            state = "done" if brand.niche and brand.platforms and brand.formats else "todo"
        elif step.key == "analysis":
            state = "done" if watches_competition else "todo"
        elif step.key == "topics":
            state = "done" if has_chosen_topic else "todo"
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
