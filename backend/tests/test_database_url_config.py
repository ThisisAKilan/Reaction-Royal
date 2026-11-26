from app.core.config import Settings


def test_render_postgres_url_is_normalized_for_async_engine(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@db-host:5432/reaction_royale")
    monkeypatch.setenv("SYNC_DATABASE_URL", "")
    settings = Settings(_env_file=None)

    assert settings.effective_async_database_url == (
        "postgresql+asyncpg://user:pass@db-host:5432/reaction_royale"
    )
    assert settings.effective_sync_database_url == (
        "postgresql+psycopg://user:pass@db-host:5432/reaction_royale"
    )


def test_postgresql_url_with_explicit_sync_url_is_normalized(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db-host:5432/reaction_royale")
    monkeypatch.setenv("SYNC_DATABASE_URL", "postgres://user:pass@db-host:5432/reaction_royale")
    settings = Settings(_env_file=None)

    assert settings.effective_async_database_url.startswith("postgresql+asyncpg://")
    assert settings.effective_sync_database_url.startswith("postgresql+psycopg://")
