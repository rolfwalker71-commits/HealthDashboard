import time
from collections import defaultdict
from typing import Protocol

from redis.asyncio import Redis


class RateLimiter(Protocol):
    async def hit(self, key: str, limit: int, window: int) -> bool:
        """Zählt einen Versuch. True = erlaubt, False = Limit überschritten."""

    async def reset(self, key: str) -> None: ...


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, list[float]] = defaultdict(list)

    async def hit(self, key: str, limit: int, window: int) -> bool:
        now = time.monotonic()
        recent = [t for t in self._hits[key] if now - t < window]
        recent.append(now)
        self._hits[key] = recent
        return len(recent) <= limit

    async def reset(self, key: str) -> None:
        self._hits.pop(key, None)


class RedisRateLimiter:
    def __init__(self, redis: Redis) -> None:
        self._r = redis

    async def hit(self, key: str, limit: int, window: int) -> bool:
        k = f"rl:{key}"
        n = await self._r.incr(k)
        if n == 1:
            await self._r.expire(k, window)
        return n <= limit

    async def reset(self, key: str) -> None:
        await self._r.delete(f"rl:{key}")
