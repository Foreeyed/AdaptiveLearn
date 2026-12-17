from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

DATABASE_DRIVER = "postgresql+psycopg"


class Settings(BaseSettings):
    """Application settings loaded from environment variables.

    A local ``.env`` file is optional and must never be committed.
    """

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Adaptive Learning API"
    app_version: str = "0.1.0"
    app_env: Literal["development", "test", "production"] = "development"
    app_debug: bool = False

    api_v1_prefix: str = "/api/v1"

    # Explicit URL override (must include the SQLAlchemy driver, e.g.
    # postgresql+psycopg://...). By default the URL is assembled from the
    # POSTGRES_* fields below, which safely escapes special characters.
    public_origin: str = "http://localhost:8080"
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = ""
    auth_secret: SecretStr = SecretStr("")
    database_url: SecretStr | None = None
    postgres_host: str = "localhost"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str = "adaptive_learning"
    postgres_user: str = "adaptive"
    postgres_password: SecretStr = SecretStr("")
    database_connect_timeout_seconds: int = Field(default=3, ge=1, le=30)

    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://localhost:8080",
    ]
    cors_allow_methods: list[str] = [
        "GET",
        "POST",
        "PUT",
        "PATCH",
        "DELETE",
        "OPTIONS",
    ]
    cors_allow_headers: list[str] = [
        "Accept",
        "Authorization",
        "Content-Type",
        "X-CSRF-Token",
    ]

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        if self.app_env == "production" and self.app_debug:
            raise ValueError("APP_DEBUG must be false when APP_ENV=production")

        for field_name in ("cors_origins", "cors_allow_methods", "cors_allow_headers"):
            values = getattr(self, field_name)
            if any(value.strip() == "*" for value in values):
                raise ValueError(f"Wildcard '*' is not allowed in {field_name.upper()}")

        self.cors_origins = [origin.strip().rstrip("/") for origin in self.cors_origins]
        self.cors_allow_methods = [
            method.strip().upper() for method in self.cors_allow_methods
        ]
        self.cors_allow_headers = [header.strip() for header in self.cors_allow_headers]
        return self

    @property
    def api_docs_enabled(self) -> bool:
        """Swagger UI and OpenAPI are disabled in production by default."""
        return self.app_env != "production"

    @property
    def sqlalchemy_url(self) -> URL:
        """Build a SQLAlchemy URL without manual string interpolation.

        ``URL.create`` keeps the password separate from the string form and
        percent-encodes special characters when the URL is rendered.
        """
        if self.database_url is not None:
            raw_url = self.database_url.get_secret_value().strip()
            if raw_url:
                return make_url(raw_url)

        return URL.create(
            drivername=DATABASE_DRIVER,
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
