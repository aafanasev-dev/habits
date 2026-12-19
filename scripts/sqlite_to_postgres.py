"""Copy the Habits data from a SQLite file into the PostgreSQL database.

    python scripts/sqlite_to_postgres.py path/to/habits.db [--force-truncate]

The target is the app's normal database: DATABASE_URL, or db-credentials.json if it is empty.
The script:
  1. upgrades the target schema to the latest migration (alembic upgrade head),
  2. refuses to run if the target already has data (unless --force-truncate),
  3. copies every table in foreign-key order, keeping the original ids,
  4. moves each id sequence past the copied ids,
  5. checks that row counts and ids match.
Everything after step 1 happens in a single transaction: on any error nothing is written.
"""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import Engine, create_engine, func, select, text  # noqa: E402

from app import models  # noqa: E402

# Parents before children.
TABLES = [
    models.User.__table__,
    models.AllowedEmail.__table__,
    models.Invite.__table__,
    models.Habit.__table__,
    models.HabitLevel.__table__,
    models.Entry.__table__,
]


def _fix(value):
    # SQLite has no time zones: the app stored UTC, so make it explicit.
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def check_source(src: Engine) -> None:
    from alembic.script import ScriptDirectory
    from alembic.config import Config

    head = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_current_head()
    with src.connect() as conn:
        current = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
    if current != head:
        raise SystemExit(f"Source database is at migration {current}, expected {head}. Upgrade it first.")


def copy_tables(src: Engine, dst: Engine, force_truncate: bool = False) -> dict[str, int]:
    """Copy all rows from src into dst (which must already have the schema)."""
    names = ", ".join(t.name for t in TABLES)
    counts: dict[str, int] = {}
    with src.connect() as s, dst.begin() as d:
        existing = {t.name: d.execute(select(func.count()).select_from(t)).scalar() for t in TABLES}
        if any(existing.values()):
            if not force_truncate:
                raise SystemExit(
                    "The target database already has data "
                    f"({', '.join(f'{k}={v}' for k, v in existing.items() if v)}). "
                    "Re-run with --force-truncate to replace it."
                )
            d.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))

        for table in TABLES:
            rows = [
                {k: _fix(v) for k, v in row._mapping.items()}
                for row in s.execute(select(table).order_by(table.c.id))
            ]
            if rows:
                d.execute(table.insert(), rows)
            counts[table.name] = len(rows)
            d.execute(text(
                f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                f"COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) FROM {table.name}"
            ))

        # Verify inside the same transaction: same counts and the same ids.
        for table in TABLES:
            src_ids = [r[0] for r in s.execute(select(table.c.id).order_by(table.c.id))]
            dst_ids = [r[0] for r in d.execute(select(table.c.id).order_by(table.c.id))]
            if src_ids != dst_ids:
                raise RuntimeError(f"Verification failed for {table.name}: ids differ")
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sqlite_file", type=Path)
    parser.add_argument("--force-truncate", action="store_true", help="empty the target tables first")
    args = parser.parse_args()

    if not args.sqlite_file.is_file():
        raise SystemExit(f"No such file: {args.sqlite_file}")

    from alembic import command
    from alembic.config import Config

    from app.config import get_settings
    from app.db import make_engine

    target_url = get_settings().database_url
    if target_url.startswith("sqlite"):
        raise SystemExit("The target is SQLite; point DATABASE_URL at PostgreSQL.")

    src = create_engine(f"sqlite:///{args.sqlite_file.resolve()}")
    check_source(src)

    print("Upgrading the target schema...")
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")

    dst = make_engine(target_url)
    print(f"Copying into {dst.url.render_as_string(hide_password=True)}")
    counts = copy_tables(src, dst, force_truncate=args.force_truncate)
    for name, n in counts.items():
        print(f"  {name:15} {n:6} rows")
    print("Done: row counts and ids verified.")


if __name__ == "__main__":
    main()
