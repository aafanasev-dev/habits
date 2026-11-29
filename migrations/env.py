from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from app import models  # noqa: F401  (registers tables on Base.metadata)
from app.config import get_settings
from app.db import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
url = get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Plain engine on purpose: app.db.make_engine turns SQLite foreign keys ON, and then a
    # batch migration (which drops and recreates a table) would cascade-delete child rows.
    # On PostgreSQL batch mode emits ordinary ALTER TABLE statements.
    engine = create_engine(url, connect_args={} if url.startswith("sqlite") else {"connect_timeout": 10})
    with engine.connect() as connection:
        # render_as_batch lets ALTER TABLE work on SQLite; harmless on Postgres.
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
