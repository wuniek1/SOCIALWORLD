"""Aktualizacja bazy z poprzednich wersji: kroki jednorazowe i brakujące kolumny."""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlmodel import SQLModel

STEPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("0.8.4-unified-discovery", (
        "DROP TABLE IF EXISTS discoverycandidate",
        "UPDATE dismissedchannel SET external_id = 'youtube:' || external_id WHERE external_id NOT LIKE '%:%'",
    )),
)


def _add_missing_columns(engine: Engine) -> None:
    """Nowe pola w istniejących tabelach dostają kolumnę z wartością domyślną."""
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table in SQLModel.metadata.sorted_tables:
            if not inspector.has_table(table.name):
                continue
            existing = {column["name"] for column in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing:
                    continue
                default = column.default.arg if column.default is not None and not callable(column.default.arg) else None
                clause = f" DEFAULT {_literal(default)}" if default is not None else ""
                connection.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" '
                                        f"{column.type.compile(engine.dialect)}{clause}"))


def _literal(value) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def apply(engine: Engine) -> None:
    SQLModel.metadata.create_all(engine)
    _add_missing_columns(engine)
    with engine.begin() as connection:
        done = {row[0] for row in connection.execute(text("SELECT id FROM appliedmigration"))}
        for step_id, statements in STEPS:
            if step_id in done:
                continue
            for statement in statements:
                connection.execute(text(statement))
            connection.execute(text("INSERT INTO appliedmigration (id, applied_at) VALUES (:id, CURRENT_TIMESTAMP)"),
                               {"id": step_id})
