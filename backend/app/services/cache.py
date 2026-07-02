import json
import time

from ..config import get_settings

try:
    import redis.asyncio as aioredis
except ImportError:  # pragma: no cover
    aioredis = None


class MemoryCache:
    """Fallback when Redis isn't reachable, so local dev never hard-depends
    on a Redis daemon. Same interface as RedisCache."""

    def __init__(self):
        self._store: dict[str, tuple[float, str]] = {}

    async def get(self, key: str):
        item = self._store.get(key)
        if item is None:
            return None
        expires, value = item
        if expires < time.monotonic():
            del self._store[key]
            return None
        return json.loads(value)

    async def set(self, key: str, value, ttl_seconds: int):
        # Opportunistic sweep keeps the dict from growing unbounded.
        if len(self._store) > 2048:
            now = time.monotonic()
            for k in [k for k, (exp, _) in self._store.items() if exp < now]:
                del self._store[k]
        self._store[key] = (time.monotonic() + ttl_seconds, json.dumps(value, default=str))

    async def delete_prefix(self, prefix: str):
        for k in [k for k in self._store if k.startswith(prefix)]:
            del self._store[k]


class RedisCache:
    def __init__(self, url: str):
        self._redis = aioredis.from_url(url, decode_responses=True)

    async def get(self, key: str):
        try:
            raw = await self._redis.get(key)
        except Exception:
            return None
        return json.loads(raw) if raw is not None else None

    async def set(self, key: str, value, ttl_seconds: int):
        try:
            await self._redis.set(key, json.dumps(value, default=str), ex=ttl_seconds)
        except Exception:
            pass

    async def delete_prefix(self, prefix: str):
        try:
            async for k in self._redis.scan_iter(f"{prefix}*"):
                await self._redis.delete(k)
        except Exception:
            pass


_cache = None


async def get_cache():
    """Prefers Redis; silently falls back to in-memory if it's not running."""
    global _cache
    if _cache is not None:
        return _cache
    s = get_settings()
    if s.cache_enabled and aioredis is not None:
        candidate = RedisCache(s.redis_url)
        try:
            await candidate._redis.ping()
            _cache = candidate
            return _cache
        except Exception:
            pass
    _cache = MemoryCache()
    return _cache
