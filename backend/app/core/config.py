"""Application configuration loaded from environment variables (prefix ``DCRIS_``)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, PostgresDsn, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="DCRIS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "DCRIS API"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+psycopg://dcris:dcris@localhost:5432/dcris"),
    )
    # Comma-separated in the environment, e.g. "http://localhost:5173,http://127.0.0.1:5173".
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]

    # Protected evidence storage root. Must never be inside a public web root.
    storage_root: Path = Path("./storage")

    # Maximum accepted size of one evidence upload. Files are parsed in memory.
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)

    # Failed sign-ins allowed per email and per client IP within the window.
    login_max_failures: int = Field(default=10, ge=1, le=1000)
    login_failure_window_seconds: int = Field(default=900, ge=10, le=86_400)

    # --- Authentication sessions (Milestone 1) ---
    session_cookie_name: str = "dcris_session"
    # Absolute session lifetime; a new sign-in is required afterwards.
    session_ttl_minutes: int = Field(default=480, ge=5, le=10_080)
    # Send the session cookie only over HTTPS. Always enforced in production.
    session_cookie_secure: bool = False

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def _reject_wildcard(cls, value: list[str]) -> list[str]:
        if "*" in value:
            raise ValueError("Wildcard CORS origin is not allowed; list explicit origins.")
        return value

    @property
    def docs_enabled(self) -> bool:
        """Interactive API docs are disabled in production."""
        return self.environment != "production"

    @property
    def cookie_secure(self) -> bool:
        return self.session_cookie_secure or self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
