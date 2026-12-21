import sqlite3

from sqlalchemy import inspect, text

from studio.db import make_engine


def test_database_from_083_is_upgraded(tmp_path):
    path = tmp_path / "old.sqlite3"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE brand (id VARCHAR PRIMARY KEY, name VARCHAR, niche VARCHAR);
        INSERT INTO brand (id, name, niche) VALUES ('b1', 'Stara marka', 'kawa');
        CREATE TABLE discoverycandidate (id INTEGER PRIMARY KEY, brand_id VARCHAR, external_id VARCHAR);
        CREATE TABLE dismissedchannel (id INTEGER PRIMARY KEY, brand_id VARCHAR, external_id VARCHAR, created_at DATETIME);
        INSERT INTO dismissedchannel (brand_id, external_id) VALUES ('b1', 'UCaaaaaaaaaaaaaaaaaaaaaa');
    """)
    db.close()

    engine = make_engine(f"sqlite:///{path}")
    tables = inspect(engine).get_table_names()
    assert "discoverycandidate" not in tables
    assert "competitorcandidate" in tables
    with engine.connect() as connection:
        assert connection.execute(text("SELECT name, market FROM brand")).one() == ("Stara marka", "Polska")
        assert connection.execute(text("SELECT external_id FROM dismissedchannel")).scalar() == "youtube:UCaaaaaaaaaaaaaaaaaaaaaa"

    make_engine(f"sqlite:///{path}")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT external_id FROM dismissedchannel")).scalar() == "youtube:UCaaaaaaaaaaaaaaaaaaaaaa"


def test_daily_schedules_become_weekly(tmp_path):
    path = tmp_path / "old.sqlite3"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE brand (id VARCHAR PRIMARY KEY, name VARCHAR, niche VARCHAR);
        INSERT INTO brand (id, name, niche) VALUES ('b1', 'Codzienna', 'kawa'), ('b2', 'Wyłączona', 'herbata');
        CREATE TABLE topicsettings (brand_id VARCHAR PRIMARY KEY, daily BOOLEAN NOT NULL, daily_time VARCHAR NOT NULL,
                                    focus VARCHAR NOT NULL);
        INSERT INTO topicsettings VALUES ('b1', 1, '06:15', ''), ('b2', 0, '07:30', '');
        CREATE TABLE refreshsettings (brand_id VARCHAR PRIMARY KEY, frequency VARCHAR NOT NULL, time VARCHAR NOT NULL,
                                      last_run_at DATETIME, last_result VARCHAR NOT NULL);
        INSERT INTO refreshsettings VALUES ('b1', 'daily', '06:00', NULL, ''), ('b2', 'weekly', '05:00', NULL, '');
    """)
    db.close()

    engine = make_engine(f"sqlite:///{path}")
    with engine.connect() as connection:
        topics = connection.execute(text("SELECT brand_id, weekly, weekday, time FROM topicsettings ORDER BY brand_id")).all()
        refresh = connection.execute(text("SELECT brand_id, days FROM refreshsettings ORDER BY brand_id")).all()
    assert topics == [("b1", 1, 0, "06:15"), ("b2", 0, 0, "07:30")]
    assert refresh == [("b1", "[0, 3]"), ("b2", "[0]")]
    columns = {c["name"] for c in inspect(engine).get_columns("topicsettings")}
    assert "daily" not in columns and "daily_time" not in columns
    with engine.begin() as connection:  # nowy wiersz przechodzi bez starych kolumn NOT NULL
        connection.execute(text("INSERT INTO topicsettings (brand_id, weekly, weekday, time, focus) VALUES ('b3', 1, 2, '08:00', '')"))
