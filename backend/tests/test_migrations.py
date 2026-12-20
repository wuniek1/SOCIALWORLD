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
