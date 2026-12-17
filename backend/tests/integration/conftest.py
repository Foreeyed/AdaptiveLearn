import os

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_engine


@pytest.fixture(scope="session")
def db_engine():
    if os.environ.get("RUN_DB_TESTS") != "1":
        pytest.skip("Use scripts/test-db.sh for isolated PostgreSQL tests")

    url = settings.sqlalchemy_url
    if (
        settings.app_env != "test"
        or settings.database_url is not None
        or url.host != "db-test"
        or url.port != 5432
        or url.database != "adaptive_test"
        or url.username != "adaptive_test"
    ):
        pytest.fail("Refusing to run outside the isolated test database")

    engine = get_engine()
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT current_database()")) == "adaptive_test"
        assert conn.dialect.server_version_info >= (16,)
    yield engine
    engine.dispose()


@pytest.fixture
def db(db_engine):
    with Session(db_engine) as session:
        yield session
        session.rollback()
