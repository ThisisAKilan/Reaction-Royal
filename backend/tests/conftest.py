"""Shared Pytest fixtures for Reaction Royale unit and integration tests."""

import os
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Configure test defaults before importing app modules
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "memory://")
os.environ.setdefault("ROUND_COUNTDOWN_SECONDS", "0")
os.environ.setdefault("ROUND_DURATION_SECONDS", "10")
os.environ.setdefault("ROUND_TRANSITION_SECONDS", "0")
os.environ.setdefault("HOST_CREATION_KEY", "test-host-creation-key-with-long-enough-value")

TEST_HOST_CREATION_KEY = os.environ["HOST_CREATION_KEY"]

from app.database import session as db_session  # noqa: E402
from app.database.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.redis.client import redis_manager  # noqa: E402
from app.services.match_service import round_timers  # noqa: E402


@pytest_asyncio.fixture()
async def test_db_engine(tmp_path):
    db_file = tmp_path / "test_reaction_royale.sqlite"
    url = f"sqlite+aiosqlite:///{db_file}"
    eng = create_async_engine(url, connect_args={"check_same_thread": False})
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(bind=eng, class_=AsyncSession, expire_on_commit=False, autoflush=False)
    orig_engine = db_session.engine
    orig_maker = db_session.AsyncSessionLocal
    db_session.engine = eng
    db_session.AsyncSessionLocal = session_maker

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_db] = override_get_db
    await redis_manager.connect(os.environ.get("TEST_REDIS_URL", "memory://"))

    yield session_maker

    await round_timers.cancel_all()
    app.dependency_overrides.clear()
    await redis_manager.close()
    db_session.engine = orig_engine
    db_session.AsyncSessionLocal = orig_maker
    await eng.dispose()


@pytest_asyncio.fixture()
async def client(test_db_engine) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://testserver",
        headers={"X-Host-Creation-Key": TEST_HOST_CREATION_KEY},
    ) as ac:
        yield ac
