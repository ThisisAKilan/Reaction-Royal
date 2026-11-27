"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import List
from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central settings for Reaction Royale backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: str = Field(default="development", alias="ENVIRONMENT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    database_url: str = Field(
        default="postgresql+asyncpg://reaction_user:reaction_pass@localhost:5432/reaction_royale",
        alias="DATABASE_URL",
    )
    sync_database_url: str = Field(
        default="",
        alias="SYNC_DATABASE_URL",
    )
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        alias="REDIS_URL",
    )

    secret_key: str = Field(
        default="dev-only-change-me-secret-key-64-chars-minimum-entropy-0001",
        alias="SECRET_KEY",
    )
    host_token_secret: str = Field(
        default="dev-only-change-me-host-token-secret-64-chars-minimum-0002",
        alias="HOST_TOKEN_SECRET",
    )
    player_session_secret: str = Field(
        default="dev-only-change-me-player-session-secret-64-chars-min-0003",
        alias="PLAYER_SESSION_SECRET",
    )
    host_creation_key: str = Field(default="", alias="HOST_CREATION_KEY")

    public_app_url: str = Field(default="http://localhost:5173", alias="PUBLIC_APP_URL")
    frontend_url: str = Field(default="http://localhost:5173", alias="FRONTEND_URL")
    backend_url: str = Field(default="http://localhost:8000", alias="BACKEND_URL")
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    grid_min_number: int = Field(default=1, alias="GRID_MIN_NUMBER")
    grid_max_number: int = Field(default=99, alias="GRID_MAX_NUMBER")
    round_countdown_seconds: int = Field(default=3, alias="ROUND_COUNTDOWN_SECONDS")
    round_duration_seconds: int = Field(default=20, alias="ROUND_DURATION_SECONDS")
    round_transition_seconds: int = Field(default=3, alias="ROUND_TRANSITION_SECONDS")
    room_ttl_seconds: int = Field(default=86400, alias="ROOM_TTL_SECONDS")
    max_username_length: int = Field(default=24, alias="MAX_USERNAME_LENGTH")

    rate_limit_requests_per_minute: int = Field(default=120, alias="RATE_LIMIT_REQUESTS_PER_MINUTE")
    ws_rate_limit_events_per_second: int = Field(default=20, alias="WS_RATE_LIMIT_EVENTS_PER_SECOND")

    @model_validator(mode="after")
    def validate_production_settings(self):
        if self.environment.lower() not in {"production", "prod"}:
            return self

        public_url = self.public_app_url.lower()
        if not public_url.startswith("https://"):
            raise ValueError("PUBLIC_APP_URL must use HTTPS in production")
        if "localhost" in public_url or "127.0.0.1" in public_url:
            raise ValueError("PUBLIC_APP_URL cannot use localhost or 127.0.0.1 in production")

        if self.database_url.startswith("sqlite"):
            raise ValueError("SQLite is not supported for production deployment; use PostgreSQL")
        if self.redis_url.startswith("memory://"):
            raise ValueError("In-memory Redis is not supported for production deployment")

        placeholder_values = (
            "replace-with",
            "dev-only-change-me",
        )
        for name, value in (
            ("SECRET_KEY", self.secret_key),
            ("HOST_TOKEN_SECRET", self.host_token_secret),
            ("PLAYER_SESSION_SECRET", self.player_session_secret),
            ("HOST_CREATION_KEY", self.host_creation_key),
        ):
            if len(value) < 64 or value.lower().startswith(placeholder_values):
                raise ValueError(f"{name} must be a cryptographically secure 64+ character production secret")

        cors_origins = self.cors_origins_list
        if not cors_origins:
            raise ValueError("CORS_ORIGINS must contain the deployed frontend origin")
        for origin in cors_origins:
            if not origin.startswith("https://"):
                raise ValueError("CORS_ORIGINS entries must use HTTPS in production")
        return self

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_async_database_url(self) -> str:
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+asyncpg://", 1)
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return self.database_url

    @property
    def effective_sync_database_url(self) -> str:
        if self.sync_database_url:
            if self.sync_database_url.startswith("postgres://"):
                return self.sync_database_url.replace("postgres://", "postgresql+psycopg://", 1)
            if self.sync_database_url.startswith("postgresql://"):
                return self.sync_database_url.replace("postgresql://", "postgresql+psycopg://", 1)
            return self.sync_database_url
        if self.database_url.startswith("postgresql+asyncpg://"):
            return self.database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgres://"):
            return self.database_url.replace("postgres://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+psycopg://", 1)
        if self.database_url.startswith("sqlite+aiosqlite://"):
            return self.database_url.replace("sqlite+aiosqlite://", "sqlite://", 1)
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
