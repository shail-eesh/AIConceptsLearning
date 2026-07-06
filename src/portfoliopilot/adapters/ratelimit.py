"""Rate limiter adapters (fixed-window counter).

CONCEPT: rate limiting & cost-DoS defense (see docs/concepts/auth-ratelimit.md)

Fixed-window algorithm: bucket time into `window_seconds` slots; count hits per (key,
window); allow while the count is within `limit`. Simple and cheap. The trade-off (a burst
straddling a window boundary can briefly exceed the limit) is acceptable here and documented.

Two adapters implement the `RateLimiter` port: in-memory (dev/tests, single process) and
Redis (shared across workers, atomic INCR+EXPIRE).
"""

from __future__ import annotations

import time

from redis.asyncio import Redis


class InMemoryRateLimiter:
    """Process-local fixed-window limiter. Implements `RateLimiter`."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    async def allow(self, key: str, *, limit: int, window_seconds: int) -> bool:
        bucket = int(time.time()) // window_seconds
        bucket_key = f"{key}:{bucket}"
        count = self._counts.get(bucket_key, 0) + 1
        self._counts[bucket_key] = count
        # Opportunistically drop old buckets so the dict doesn't grow forever.
        if len(self._counts) > 10_000:
            self._counts = {k: v for k, v in self._counts.items() if k.endswith(f":{bucket}")}
        return count <= limit


class RedisRateLimiter:
    """Redis fixed-window limiter shared across workers. Implements `RateLimiter`."""

    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def allow(self, key: str, *, limit: int, window_seconds: int) -> bool:
        bucket = int(time.time()) // window_seconds
        bucket_key = f"rl:{key}:{bucket}"
        # INCR returns the new count; set the TTL on first hit so the key self-expires.
        count = await self._redis.incr(bucket_key)
        if count == 1:
            await self._redis.expire(bucket_key, window_seconds)
        return int(count) <= limit
