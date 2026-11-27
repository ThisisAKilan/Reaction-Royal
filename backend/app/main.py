"""FastAPI application entrypoint with lifespan management for Redis, DB, and WebSockets."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_health import router as health_router
from app.api.routes_rooms import router as rooms_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database import session as db_session
from app.database.session import engine, init_db_models
from app.redis.client import redis_manager
from app.services.match_service import resume_active_matches, round_timers
from app.websocket.manager import ws_manager

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info("Starting Reaction Royale backend in %s mode", settings.environment)

    if settings.database_url.startswith("sqlite"):
        await init_db_models(engine)

    try:
        await redis_manager.connect(settings.redis_url)
        await ws_manager.start_pubsub_listener()
    except Exception as exc:
        logger.warning("Redis unavailable at startup (%s); continuing with degraded cache", exc)

    await resume_active_matches(db_session.AsyncSessionLocal)
    yield

    await round_timers.cancel_all()
    await ws_manager.stop_pubsub_listener()
    await redis_manager.close()
    await engine.dispose()
    logger.info("Reaction Royale backend shutdown complete")


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="Reaction Royale API",
        description="Real-time multiplayer 40-button visual-search reaction competition backend.",
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health_router)
    application.include_router(rooms_router)
    return application


app = create_app()
