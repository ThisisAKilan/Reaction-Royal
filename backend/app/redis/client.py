"""Redis async client, room/session/leaderboard state helpers, and Pub/Sub manager."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Awaitable, Callable, Dict, Optional

import redis.asyncio as aioredis

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RedisManager:
    """Manages Redis connections, active room state, and cross-instance Pub/Sub."""

    def __init__(self) -> None:
        self.client: Optional[aioredis.Redis] = None
        self.pubsub_client: Optional[aioredis.Redis] = None
        self._is_fake: bool = False

    async def connect(self, redis_url: Optional[str] = None) -> None:
        settings = get_settings()
        url = redis_url or settings.redis_url
        if url.startswith("memory://"):
            import fakeredis.aioredis as fakeredis_aio

            self.client = fakeredis_aio.FakeRedis(decode_responses=True)
            self.pubsub_client = self.client
            self._is_fake = True
            return

        self.client = aioredis.from_url(
            url,
            encoding="utf-8",
            decode_responses=True,
            max_connections=100,
            socket_connect_timeout=3,
            socket_timeout=5,
        )
        self.pubsub_client = aioredis.from_url(
            url,
            encoding="utf-8",
            decode_responses=True,
            max_connections=50,
            socket_connect_timeout=3,
        )
        self._is_fake = False

    async def close(self) -> None:
        if self.pubsub_client and not self._is_fake:
            await self.pubsub_client.aclose()
        if self.client:
            await self.client.aclose()
        self.client = None
        self.pubsub_client = None

    async def health_check(self) -> bool:
        if not self.client:
            return False
        try:
            res = await self.client.ping()
            return bool(res)
        except Exception as exc:
            logger.warning("Redis health check failed: %s", exc)
            return False

    async def set_room_state(
        self, room_id: str, state: Dict[str, Any], ttl_seconds: int = 86400
    ) -> bool:
        if not self.client:
            return False
        try:
            await self.client.set(f"rr:room:{room_id}:state", json.dumps(state), ex=ttl_seconds)
            return True
        except Exception as exc:
            logger.warning("Failed to cache room state in Redis: %s", exc)
            return False

    async def get_room_state(self, room_id: str) -> Optional[Dict[str, Any]]:
        if not self.client:
            return None
        try:
            raw = await self.client.get(f"rr:room:{room_id}:state")
            return json.loads(raw) if raw else None
        except Exception:
            return None

    async def set_player_session(
        self, session_id: str, payload: Dict[str, Any], ttl_seconds: int = 86400
    ) -> None:
        if not self.client:
            return
        try:
            await self.client.set(f"rr:session:{session_id}", json.dumps(payload), ex=ttl_seconds)
        except Exception as exc:
            logger.warning("Failed to cache player session: %s", exc)

    async def set_round_eligibility(
        self, room_id: str, round_id: str, player_ids: list[str], ttl_seconds: int = 86400
    ) -> None:
        if not self.client or not player_ids:
            return
        try:
            key = f"rr:room:{room_id}:round:{round_id}:eligible"
            await self.client.delete(key)
            await self.client.sadd(key, *player_ids)
            await self.client.expire(key, ttl_seconds)
        except Exception as exc:
            logger.warning("Failed to store round eligibility in Redis: %s", exc)

    async def update_leaderboard_cache(
        self, room_id: str, entries: list[dict], ttl_seconds: int = 86400
    ) -> None:
        if not self.client:
            return
        try:
            pipe = self.client.pipeline()
            zkey = f"rr:room:{room_id}:leaderboard:zset"
            ckey = f"rr:room:{room_id}:leaderboard:json"
            pipe.delete(zkey)
            if entries:
                pipe.zadd(zkey, {e["match_player_id"]: float(e["cumulative_score"]) for e in entries})
                pipe.expire(zkey, ttl_seconds)
            pipe.set(ckey, json.dumps(entries), ex=ttl_seconds)
            await pipe.execute()
        except Exception as exc:
            logger.warning("Failed to update leaderboard in Redis: %s", exc)

    async def set_presence(
        self,
        room_id: str,
        actor_id: str,
        connected: bool,
        connection_id: str,
    ) -> None:
        if not self.client:
            return
        try:
            key = f"rr:room:{room_id}:presence:{actor_id}"
            if connected:
                await self.client.sadd(key, connection_id)
                await self.client.expire(key, 90)
            else:
                await self.client.srem(key, connection_id)
                if await self.client.scard(key) == 0:
                    await self.client.delete(key)
        except Exception as exc:
            logger.warning("Failed to update WebSocket presence for room %s: %s", room_id, exc)

    async def get_presence_states(
        self, room_id: str, actor_ids: list[str]
    ) -> Optional[Dict[str, bool]]:
        if not self.client:
            return None
        if not actor_ids:
            return {}
        try:
            pipe = self.client.pipeline(transaction=False)
            for actor_id in actor_ids:
                pipe.scard(f"rr:room:{room_id}:presence:{actor_id}")
            counts = await pipe.execute()
            return {actor_id: bool(count) for actor_id, count in zip(actor_ids, counts)}
        except Exception as exc:
            logger.warning("Failed to read WebSocket presence for room %s: %s", room_id, exc)
            return None

    async def cleanup_room(self, room_id: str) -> None:
        if not self.client:
            return
        try:
            keys = [
                f"rr:room:{room_id}:state",
                f"rr:room:{room_id}:presence",
                f"rr:room:{room_id}:leaderboard:zset",
                f"rr:room:{room_id}:leaderboard:json",
            ]
            await self.client.delete(*keys)
        except Exception:
            pass

    async def publish_room_event(self, room_id: str, event: Dict[str, Any]) -> bool:
        if not self.client:
            return False
        try:
            subscribers = await self.client.publish(f"rr:channel:{room_id}", json.dumps(event))
            return subscribers > 0
        except Exception as exc:
            logger.warning("Redis publish failed for room %s: %s", room_id, exc)
            return False

    async def subscribe_all_rooms(
        self,
        handler: Callable[[str, Dict[str, Any]], Awaitable[None]],
        ready: Optional[asyncio.Event] = None,
    ) -> None:
        """Listen on pattern rr:channel:* and forward cross-instance events to local sockets."""
        if not self.pubsub_client:
            return
        pubsub = self.pubsub_client.pubsub()
        await pubsub.psubscribe("rr:channel:*")
        if ready:
            ready.set()
        try:
            async for message in pubsub.listen():
                if message is None or message.get("type") != "pmessage":
                    continue
                channel = message.get("channel", "")
                if not channel.startswith("rr:channel:"):
                    continue
                room_id = channel.split("rr:channel:", 1)[1]
                data_raw = message.get("data")
                if not isinstance(data_raw, str):
                    continue
                try:
                    payload = json.loads(data_raw)
                    await handler(room_id, payload)
                except Exception as exc:
                    logger.warning("Error handling pubsub message: %s", exc)
        finally:
            if ready:
                ready.clear()
            await pubsub.punsubscribe("rr:channel:*")
            await pubsub.aclose()


redis_manager = RedisManager()
