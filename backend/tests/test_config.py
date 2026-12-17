import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from app.core.config import DATABASE_DRIVER, Settings


def test_sqlalchemy_url_escapes_special_characters() -> None:
    password = "p@ss:/?#[]% word"
    config = Settings(
        postgres_host="db",
        postgres_port=5432,
        postgres_db="adaptive",
        postgres_user="adaptive",
        postgres_password=password,
    )

    url = config.sqlalchemy_url
    rendered = url.render_as_string(hide_password=False)
    parsed = make_url(rendered)

    assert url.drivername == DATABASE_DRIVER
    assert parsed.username == "adaptive"
    assert parsed.password == password
    assert parsed.host == "db"
    assert parsed.port == 5432
    assert parsed.database == "adaptive"
    assert password not in rendered


def test_explicit_database_url_takes_precedence() -> None:
    config = Settings(
        database_url="postgresql+psycopg://user:p%40ss@db:5432/adaptive",
        postgres_password="ignored",
    )

    assert config.sqlalchemy_url.password == "p@ss"
    assert config.sqlalchemy_url.host == "db"


def test_production_rejects_debug_mode() -> None:
    with pytest.raises(ValidationError, match="APP_DEBUG"):
        Settings(app_env="production", app_debug=True)


def test_wildcards_are_rejected() -> None:
    for field in ("cors_origins", "cors_allow_methods", "cors_allow_headers"):
        with pytest.raises(ValidationError, match="Wildcard"):
            Settings(**{field: ["*"]})


def test_docs_are_disabled_in_production() -> None:
    production = Settings(app_env="production", app_debug=False)
    development = Settings(app_env="development", app_debug=False)

    assert production.api_docs_enabled is False
    assert development.api_docs_enabled is True


def test_cors_values_are_normalised() -> None:
    config = Settings(
        cors_origins=["http://localhost:5173/"],
        cors_allow_methods=["get", "post"],
        cors_allow_headers=[" x-csrf-token "],
    )

    assert config.cors_origins == ["http://localhost:5173"]
    assert config.cors_allow_methods == ["GET", "POST"]
    assert config.cors_allow_headers == ["x-csrf-token"]
