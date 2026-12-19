"""Lazy PostgreSQL engine, session factory and shared ORM metadata."""

import logging
from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import MetaData, create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)


POOL_SIZE = 15


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "pk": "pk_%(table_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        }
    )


@lru_cache
def get_engine() -> Engine:
    """Return the process-wide SQLAlchemy engine.

    ``URL.create`` in settings keeps the password out of the rendered URL and
    percent-encodes special characters correctly.
    """
    return create_engine(
        settings.sqlalchemy_url,
        pool_pre_ping=True,
        pool_size=POOL_SIZE,
        max_overflow=0,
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
