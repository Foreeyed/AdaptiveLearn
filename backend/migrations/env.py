"""Use an explicit migration target, never the application's implicit .env."""

import os

from alembic import context
from alembic.util import CommandError
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url

import app.models  # noqa: F401 - Register all domain tables before comparing schemas.
from app.core.database import Base


def run_migrations() -> None:
    options = {"target_metadata": Base.metadata, "compare_server_default": True}
    if context.is_offline_mode():
        context.configure(dialect_name="postgresql", literal_binds=True, **options)
        with context.begin_transaction():
            context.run_migrations()
        return

    target = os.environ.get("ALEMBIC_DATABASE_URL")
    if not target:
        raise CommandError("Set ALEMBIC_DATABASE_URL explicitly before connecting")
    url = make_url(target)
    if url.drivername != "postgresql+psycopg" or not url.database or not url.host:
        raise CommandError("Expected an explicit postgresql+psycopg host and database")
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    with engine.connect() as connection:
        context.configure(connection=connection, **options)
        with context.begin_transaction():
            context.run_migrations()


run_migrations()
