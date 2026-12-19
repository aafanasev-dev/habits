"""Migration 0004 on SQLite: global levels become per-habit levels, entries get their level."""
import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parent.parent


def alembic(db_url: str, *args: str) -> None:
    env = {**os.environ, "DATABASE_URL": db_url}
    subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, env=env, check=True, capture_output=True)


def test_0004_copies_levels_and_round_trips(tmp_path):
    url = f"sqlite:///{tmp_path}/m.db"
    alembic(url, "upgrade", "0003")
    eng = create_engine(url)
    with eng.begin() as c:
        c.execute(text("INSERT INTO users (id, google_sub, email, name, banned, created_at) VALUES (1, 'g', 'a@x', 'A', 0, '2026-01-01')"))
        c.execute(text("INSERT INTO levels (id, user_id, name, glow_color, sort_order) VALUES (7, 1, 'Huge', '#ff0000', 0)"))
        c.execute(text("INSERT INTO habits (id, user_id, name, description, pictogram, level_id, archived, created_at) VALUES "
                       "(1, 1, 'Run', '', 'circle:blue', 7, 0, '2026-01-01'), (2, 1, 'Read', '', 'circle:blue', NULL, 0, '2026-01-01')"))
        c.execute(text("INSERT INTO entries (id, user_id, habit_id, date, status) VALUES "
                       "(1, 1, 1, '2026-01-02', 'done'), (2, 1, 2, '2026-01-02', 'missed'), (3, 1, 1, '2026-01-03', 'planned')"))

    alembic(url, "upgrade", "head")
    with eng.connect() as c:
        levels = {r.habit_id: r for r in c.execute(text("SELECT * FROM habit_levels"))}
        assert (levels[1].alias, levels[1].glow_color, levels[1].position, levels[1].points) == ("Huge", "#ff0000", 0, None)
        assert (levels[2].alias, levels[2].glow_color) == (None, None)
        entries = dict(c.execute(text("SELECT id, level_id FROM entries")).all())
        assert entries == {1: levels[1].id, 2: levels[2].id, 3: levels[1].id}
        tables = {r[0] for r in c.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
        assert "levels" not in tables

    alembic(url, "downgrade", "0003")
    with eng.connect() as c:
        rows = c.execute(text("SELECT h.name, l.name, l.glow_color FROM habits h LEFT JOIN levels l ON l.id = h.level_id ORDER BY h.id")).all()
        assert [tuple(r) for r in rows] == [("Run", "Huge", "#ff0000"), ("Read", None, None)]
        assert c.execute(text("SELECT count(*) FROM entries")).scalar() == 3
    alembic(url, "upgrade", "head")


def test_0005_level_details_round_trip(tmp_path):
    url = f"sqlite:///{tmp_path}/m5.db"
    alembic(url, "upgrade", "head")
    eng = create_engine(url)
    with eng.connect() as c:
        cols = {r[1] for r in c.execute(text("PRAGMA table_info(habit_levels)"))}
        assert "description" in cols
        assert c.execute(text("SELECT count(*) FROM level_tags")).scalar() == 0
    alembic(url, "downgrade", "0004")
    with eng.connect() as c:
        assert "description" not in {r[1] for r in c.execute(text("PRAGMA table_info(habit_levels)"))}
    alembic(url, "upgrade", "head")
