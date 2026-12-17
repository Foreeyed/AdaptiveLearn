"""SQLAlchemy setup for PostgreSQL.

The engine is created lazily so importing the application (for tests, CLI or
OpenAPI generation) does not require a running database. Alembic migrations and
ORM models will be added in later stages; this module only provides the shared
engine, session factory and declarative base.
"""

import logging
from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Declarative base for future SQLAlchemy models."""


@lru_cache
def get_engine() -> Engine:
    """Return the process-wide SQLAlchemy engine.

    ``URL.create`` in settings keeps the password out of the rendered URL and
    percent-encodes special characters correctly.
    """
    return create_engine(
        settings.sqlalchemy_url,
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": settings.database_connect_timeout_seconds,
        },
    )


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        expire_on_commit=False,
    )


def get_db_session() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_database_connection() -> bool:
    """Return ``True`` only when PostgreSQL answers a trivial query.

    Failures are logged by exception type only: connection strings, SQL
    statements and driver messages must not leak into logs.
    """
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as exc:
        logger.warning(
            "Database readiness check failed (%s)",
            type(exc).__name__,
        )
        return False
    return True
