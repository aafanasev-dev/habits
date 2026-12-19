"""Config URL building, plus the SQLite -> PostgreSQL copy (needs TEST_DATABASE_URL)."""
import importlib.util
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url

from app import models
from app.config import Settings, database_url_from_credentials
from app.db import Base, SessionLocal, engine

ROOT = Path(__file__).resolve().parent.parent


def test_url_from_credentials_file(tmp_path):
    creds = {"database": "habits", "user": "habits", "password": "p@ss/w:rd", "host": "db.example.com", "sni_port": 5432}
    path = tmp_path / "creds.json"
    path.write_text(json.dumps(creds))
    url = make_url(database_url_from_credentials(path))
    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.password, url.host, url.port, url.database) == ("habits", "p@ss/w:rd", "db.example.com", 5432, "habits")
    assert url.query["sslmode"] == "verify-full"
    assert url.query["sslnegotiation"] == "direct"
    assert Path(url.query["sslrootcert"]).is_file()


def test_missing_credentials_file_is_a_clear_error(tmp_path):
    s = Settings(DATABASE_URL="", db_credentials_file=str(tmp_path / "nope.json"))
    with pytest.raises(RuntimeError, match="credentials file not found"):
        _ = s.database_url


def test_database_url_override_wins(tmp_path):
    assert Settings(DATABASE_URL="sqlite:///x.db").database_url == "sqlite:///x.db"


def _load_script():
    spec = importlib.util.spec_from_file_location("sqlite_to_postgres", ROOT / "scripts" / "sqlite_to_postgres.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="needs TEST_DATABASE_URL (PostgreSQL)")
def test_copy_sqlite_into_postgres(tmp_path):
    script = _load_script()
    src = create_engine(f"sqlite:///{tmp_path}/src.db")
    Base.metadata.create_all(src)
    now = datetime(2026, 11, 1, 12, 30)  # naive, as SQLite returns it
    with src.begin() as c:
        c.execute(models.User.__table__.insert(), [
            {"id": 3, "google_sub": "g3", "email": "a@x.com", "name": "A", "banned": False, "created_at": now},
            {"id": 7, "google_sub": "g7", "email": "b@x.com", "name": "B", "banned": True, "created_at": now},
        ])
        c.execute(models.AllowedEmail.__table__.insert(), [{"id": 1, "email": "a@x.com", "source": "admin", "added_at": now}])
        c.execute(models.Invite.__table__.insert(), [{"id": 2, "code": "c1", "created_by": 3, "created_at": now, "used_at": now, "used_by_email": "b@x.com"}])
        c.execute(models.Habit.__table__.insert(), [{"id": 5, "user_id": 3, "name": "Run", "description": "d", "pictogram": "icon:heart", "archived": True, "created_at": now}])
        c.execute(models.HabitLevel.__table__.insert(), [{"id": 4, "habit_id": 5, "position": 0, "alias": "L", "glow_color": "#ff0000", "points": 3}])
        c.execute(models.Entry.__table__.insert(), [{"id": 9, "user_id": 3, "habit_id": 5, "level_id": 4, "date": date(2026, 11, 2), "status": "done", "approved_at": now}])

    counts = script.copy_tables(src, engine)
    assert counts == {"users": 2, "allowed_emails": 1, "invites": 1, "habits": 1, "habit_levels": 1, "entries": 1}

    with SessionLocal() as db:
        bob = db.get(models.User, 7)
        assert bob.banned is True
        assert bob.created_at == now.replace(tzinfo=timezone.utc)
        habit = db.get(models.Habit, 5)
        assert habit.archived is True and [lv.alias for lv in habit.levels] == ["L"]
        assert db.get(models.Entry, 9).date == date(2026, 11, 2)
        # Sequences moved past the copied ids.
        new = models.User(google_sub="g8", email="c@x.com", name="C")
        db.add(new)
        db.commit()
        assert new.id == 8

    # A second run refuses because the target has data; --force-truncate replaces it.
    with pytest.raises(SystemExit):
        script.copy_tables(src, engine)
    assert script.copy_tables(src, engine, force_truncate=True)["users"] == 2
    with engine.connect() as c:
        assert c.execute(select(models.User.__table__.c.id).order_by(models.User.__table__.c.id)).scalars().all() == [3, 7]


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="needs TEST_DATABASE_URL (PostgreSQL)")
def test_migrations_run_on_postgres():
    from alembic import command
    from alembic.config import Config

    Base.metadata.drop_all(engine)
    with engine.begin() as c:
        c.execute(text("DROP TABLE IF EXISTS alembic_version"))
    from alembic.script import ScriptDirectory

    cfg = Config(str(ROOT / "alembic.ini"))
    command.upgrade(cfg, "head")
    with engine.connect() as c:
        head = ScriptDirectory.from_config(cfg).get_current_head()
        assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == head
