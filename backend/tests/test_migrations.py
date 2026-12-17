from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.util import CommandError

import app.models  # noqa: F401 - register all mapped tables
from app.core.database import Base

INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def test_alembic_never_falls_back_to_application_database(monkeypatch):
    monkeypatch.delenv("ALEMBIC_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://ignored/ignored")

    def unexpected_connection(*args, **kwargs):
        pytest.fail("Migration attempted an implicit connection")

    monkeypatch.setattr("sqlalchemy.create_engine", unexpected_connection)
    with pytest.raises(CommandError, match="ALEMBIC_DATABASE_URL"):
        command.current(Config(str(INI)))


def test_all_database_objects_have_stable_names():
    for table in Base.metadata.tables.values():
        for constraint in table.constraints | table.indexes:
            assert constraint.name
            assert len(constraint.name.encode()) <= 63
        for fk in table.foreign_key_constraints:
            assert fk.ondelete == fk.onupdate == "RESTRICT"
