"""Aktualizacja bazy z poprzednich wersji: kroki jednorazowe i brakujące kolumny."""

from collections.abc import Callable

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection, Engine
from sqlmodel import SQLModel


def _weekly_schedules(connection: Connection) -> None:
    """0.22.0: przegląd tematów raz w tygodniu (codzienny staje się poniedziałkowym), odświeżanie kont w wybrane dni
    tygodnia (codzienne: poniedziałek i czwartek, cotygodniowe: poniedziałek). Stare kolumny znikają, bo nowe
    wiersze ich nie wypełniają."""
    columns = {table: {c["name"] for c in inspect(connection).get_columns(table)}
               for table in ("topicsettings", "refreshsettings")}
    if "daily" in columns["topicsettings"]:
        connection.execute(text("UPDATE topicsettings SET weekly = daily, weekday = 0, time = daily_time"))
        connection.execute(text("ALTER TABLE topicsettings DROP COLUMN daily"))
        connection.execute(text("ALTER TABLE topicsettings DROP COLUMN daily_time"))
    if "frequency" in columns["refreshsettings"]:
        connection.execute(text("UPDATE refreshsettings SET days = CASE frequency WHEN 'daily' THEN '[0, 3]' "
                                "WHEN 'weekly' THEN '[0]' ELSE '[]' END"))
        connection.execute(text("ALTER TABLE refreshsettings DROP COLUMN frequency"))


STEPS: tuple[tuple[str, tuple[str | Callable[[Connection], None], ...]], ...] = (
    ("0.8.4-unified-discovery", (
        "DROP TABLE IF EXISTS discoverycandidate",
        "UPDATE dismissedchannel SET external_id = 'youtube:' || external_id WHERE external_id NOT LIKE '%:%'",
    )),
    ("0.22.0-weekly-schedules", (_weekly_schedules,)),
    # Sposób pracy zaczął działać: każdy zaczyna od jednego szkicu, droższe tryby włącza się świadomie.
    ("0.31.0-collaboration-opt-in", ("UPDATE teammember SET collaboration = 'single'",)),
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
                if callable(statement):
                    statement(connection)
                else:
                    connection.execute(text(statement))
            connection.execute(text("INSERT INTO appliedmigration (id, applied_at) VALUES (:id, CURRENT_TIMESTAMP)"),
                               {"id": step_id})
