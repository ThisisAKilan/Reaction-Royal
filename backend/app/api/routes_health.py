"""Health and clock-synchronization API routes."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.redis.client import redis_manager

router = APIRouter(prefix="/api", tags=["Health & Time"])


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)) -> dict:
    db_ok = False
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    redis_ok = await redis_manager.health_check()
    status_str = "healthy" if (db_ok and redis_ok) else "degraded"
    return {
        "status": status_str,
        "database": "connected" if db_ok else "disconnected",
        "redis": "connected" if redis_ok else "disconnected",
        "server_epoch_ms": round(datetime.now(timezone.utc).timestamp() * 1000.0, 2),
    }


@router.get("/time")
async def get_server_time() -> dict:
    """Lightweight endpoint for client-server clock offset estimation."""
    now = datetime.now(timezone.utc)
    return {
        "server_timestamp": now.isoformat(),
        "server_epoch_ms": round(now.timestamp() * 1000.0, 2),
    }
