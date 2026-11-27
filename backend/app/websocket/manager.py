"""WebSocket connection registry, rate limiting, and Redis Pub/Sub cross-instance fan-out."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
import time
from typing import Any, Dict, Optional, Set
import uuid

from fastapi import WebSocket

from app.redis.client import redis_manager

logger = logging.getLogger(__name__)


def build_ws_event(
    event_type: str,
    room_id: str,
    match_id: str = "",
    data: Optional[Dict[str, Any]] = None,
    round_id: Optional[str] = None,
    player_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Construct a structured, versioned WebSocket event payload."""
    now = datetime.now(timezone.utc)
    return {
        "event_id": str(uuid.uuid4()),
        "event_version": "1.0",
        "type": event_type,
        "room_id": room_id,
        "match_id": match_id,
        "round_id": round_id,
        "player_id": player_id,
        "server_timestamp": now.isoformat(),
        "server_epoch_ms": round(now.timestamp() * 1000.0, 2),
        "data": data or {},
    }


@dataclass(eq=False)
class ClientConnection:
    websocket: WebSocket
    room_id: str
    role: str  # "host" | "player" | "arena"
    actor_id: str  # match_player_id or host_session_id or arena_id
    match_id: str
    connection_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    event_timestamps: list[float] = field(default_factory=list)

    def allow_event(self, max_per_second: int = 20) -> bool:
        now = time.monotonic()
        cutoff = now - 1.0
        self.event_timestamps = [t for t in self.event_timestamps if t >= cutoff]
        if len(self.event_timestamps) >= max_per_second:
            return False
        self.event_timestamps.append(now)
        return True


class ConnectionManager:
    """Tracks local WebSocket connections and bridges rooms via Redis Pub/Sub."""

    def __init__(self) -> None:
        self._rooms: Dict[str, Set[ClientConnection]] = {}
        self._lock = asyncio.Lock()
        self._pubsub_task: Optional[asyncio.Task] = None
        self._pubsub_ready = asyncio.Event()
        self._seen_event_ids: Set[str] = set()
        self._seen_event_order: deque[str] = deque(maxlen=4096)

    async def start_pubsub_listener(self) -> None:
        if self._pubsub_task and not self._pubsub_task.done():
            if not self._pubsub_ready.is_set():
                try:
                    await asyncio.wait_for(self._pubsub_ready.wait(), timeout=5)
                except asyncio.TimeoutError:
                    logger.error("REDIS_PUBSUB_SUBSCRIPTION_NOT_READY")
                else:
                    logger.info(
                        "REDIS_PUBSUB_SUBSCRIBED timestamp=%s",
                        datetime.now(timezone.utc).isoformat(),
                    )
            return
        if redis_manager.pubsub_client is not None:
            self._pubsub_ready.clear()
            self._pubsub_task = asyncio.create_task(self._run_pubsub_loop())
            try:
                await asyncio.wait_for(self._pubsub_ready.wait(), timeout=5)
            except asyncio.TimeoutError:
                logger.error("REDIS_PUBSUB_SUBSCRIPTION_NOT_READY")

    async def _run_pubsub_loop(self) -> None:
        try:
            await redis_manager.subscribe_all_rooms(self._deliver_local, self._pubsub_ready)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.warning("Redis pubsub loop exited: %s", exc)

    async def stop_pubsub_listener(self) -> None:
        if self._pubsub_task:
            self._pubsub_task.cancel()
            try:
                await self._pubsub_task
            except asyncio.CancelledError:
                pass
            self._pubsub_task = None
        self._pubsub_ready.clear()

    async def connect(self, conn: ClientConnection) -> None:
        await conn.websocket.accept()
        async with self._lock:
            self._rooms.setdefault(conn.room_id, set()).add(conn)
        await redis_manager.set_presence(
            conn.room_id, f"{conn.role}:{conn.actor_id}", True, conn.connection_id
        )
        if conn.role == "player":
            logger.info(
                "PLAYER_WEBSOCKET_SUBSCRIBED %s",
                json.dumps(
                    {
                        "room_id": conn.room_id,
                        "match_id": conn.match_id,
                        "connection_id": conn.connection_id,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                ),
            )

    async def disconnect(self, conn: ClientConnection) -> None:
        removed = False
        async with self._lock:
            conns = self._rooms.get(conn.room_id)
            if conns and conn in conns:
                conns.discard(conn)
                removed = True
                if not conns:
                    self._rooms.pop(conn.room_id, None)
        if removed:
            await redis_manager.set_presence(
                conn.room_id, f"{conn.role}:{conn.actor_id}", False, conn.connection_id
            )

    async def actor_is_connected(self, room_id: str, role: str, actor_id: str) -> bool:
        async with self._lock:
            if any(
                conn.role == role and conn.actor_id == actor_id
                for conn in self._rooms.get(room_id, set())
            ):
                return True
        presence = await redis_manager.get_presence_states(room_id, [f"{role}:{actor_id}"])
        return bool(presence and presence.get(f"{role}:{actor_id}"))

    async def refresh_presence(self, conn: ClientConnection) -> None:
        await redis_manager.set_presence(
            conn.room_id, f"{conn.role}:{conn.actor_id}", True, conn.connection_id
        )

    async def send_personal(self, conn: ClientConnection, payload: Dict[str, Any]) -> None:
        try:
            await conn.websocket.send_json(payload)
        except Exception:
            await self.disconnect(conn)

    async def broadcast_room(
        self,
        room_id: str,
        payload: Dict[str, Any],
        target_roles: Optional[Set[str]] = None,
        target_actor_ids: Optional[Set[str]] = None,
    ) -> None:
        """
        Publish to Redis for multi-instance fan-out and fall back to local delivery
        when publishing or the local subscription is not ready.
        """
        if target_roles is not None:
            payload = {**payload, "_target_roles": list(target_roles)}
        if target_actor_ids is not None:
            payload = {**payload, "_target_actor_ids": list(target_actor_ids)}

        pubsub_active = (
            redis_manager.client is not None
            and self._pubsub_task is not None
            and not self._pubsub_task.done()
        )
        if pubsub_active:
            published = await redis_manager.publish_room_event(room_id, payload)
        else:
            published = False
        if not pubsub_active or not published or not self._pubsub_ready.is_set():
            await self._deliver_local(room_id, payload)

    async def _deliver_local(self, room_id: str, payload: Dict[str, Any]) -> None:
        target_roles = payload.get("_target_roles")
        target_actor_ids = payload.get("_target_actor_ids")
        clean_payload = payload
        if "_target_roles" in payload or "_target_actor_ids" in payload:
            clean_payload = {
                k: v
                for k, v in payload.items()
                if k not in {"_target_roles", "_target_actor_ids"}
            }

        event_id = payload.get("event_id")
        async with self._lock:
            if event_id:
                if event_id in self._seen_event_ids:
                    return
                if len(self._seen_event_order) == self._seen_event_order.maxlen:
                    expired_id = self._seen_event_order.popleft()
                    self._seen_event_ids.discard(expired_id)
                self._seen_event_order.append(event_id)
                self._seen_event_ids.add(event_id)
            conns = list(self._rooms.get(room_id, set()))

        if not conns:
            return

        async def _safe_send(c: ClientConnection) -> None:
            if target_roles and c.role not in target_roles:
                return
            if target_actor_ids and c.actor_id not in target_actor_ids:
                return
            try:
                await c.websocket.send_json(clean_payload)
                if clean_payload.get("type") == "round_started" and c.role == "player":
                    data = clean_payload.get("data") or {}
                    logger.info(
                        "PLAYER_WEBSOCKET_EVENT_DELIVERED %s",
                        json.dumps(
                            {
                                "room_id": room_id,
                                "match_id": clean_payload.get("match_id"),
                                "round_number": data.get("round_number"),
                                "connection_id": c.connection_id,
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                            },
                            separators=(",", ":"),
                            sort_keys=True,
                        ),
                    )
            except Exception as exc:
                if clean_payload.get("type") == "round_started" and c.role == "player":
                    logger.exception(
                        "PLAYER_WEBSOCKET_EVENT_DELIVERY_FAILED room_id=%s match_id=%s round_number=%s",
                        room_id,
                        clean_payload.get("match_id"),
                        (clean_payload.get("data") or {}).get("round_number"),
                    )
                await self.disconnect(c)

        await asyncio.gather(*[_safe_send(c) for c in conns], return_exceptions=True)

    async def send_to_player(self, room_id: str, match_player_id: str, payload: Dict[str, Any]) -> None:
        await self.broadcast_room(
            room_id,
            payload,
            target_roles={"player"},
            target_actor_ids={match_player_id},
        )


ws_manager = ConnectionManager()
