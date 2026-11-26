"""Sliding-window rate limiting backed by Redis with safe in-process fallback."""

import time
from collections import defaultdict, deque
from typing import Deque, Dict

from fastapi import HTTPException, status


class RateLimiter:
    """Per-key sliding-window rate limiter."""

    def __init__(self) -> None:
        self._local_windows: Dict[str, Deque[float]] = defaultdict(deque)

    async def check(
        self,
        key: str,
        limit: int,
        window_seconds: int,
        redis_client=None,
    ) -> None:
        """Raise HTTP 429 if key exceeds limit within window_seconds."""
        if limit <= 0:
            return
        if redis_client is not None:
            try:
                now = time.time()
                min_score = now - window_seconds
                pipe = redis_client.pipeline()
                redis_key = f"rl:{key}"
                pipe.zremrangebyscore(redis_key, 0, min_score)
                pipe.zadd(redis_key, {f"{now}:{id(pipe)}": now})
                pipe.zcard(redis_key)
                pipe.expire(redis_key, window_seconds + 5)
                results = await pipe.execute()
                count = int(results[2])
                if count > limit:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Too many requests. Please slow down.",
                    )
                return
            except HTTPException:
                raise
            except Exception:
                # Fall through to local sliding window if Redis is transiently unreachable
                pass

        now = time.monotonic()
        dq = self._local_windows[key]
        cutoff = now - window_seconds
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please slow down.",
            )
        dq.append(now)


rate_limiter = RateLimiter()
