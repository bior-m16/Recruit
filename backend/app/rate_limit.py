import time
from collections import defaultdict

from fastapi import HTTPException, Request


class RateLimiter:
    """In-memory sliding-window limiter, keyed per (bucket, client).

    Good enough for a single-process deployment; swap the store for Redis
    when running multiple workers (the interface stays the same).
    """

    def __init__(self):
        self._hits: dict[tuple, list[float]] = defaultdict(list)

    def check(self, bucket: str, key: str, limit: int, window_seconds: int):
        now = time.monotonic()
        hits = self._hits[(bucket, key)]
        cutoff = now - window_seconds
        while hits and hits[0] < cutoff:
            hits.pop(0)
        if len(hits) >= limit:
            raise HTTPException(429, "Too many requests, slow down")
        hits.append(now)


_limiter = RateLimiter()


def rate_limit(bucket: str, limit: int, window_seconds: int):
    async def dep(request: Request):
        client = request.client.host if request.client else "unknown"
        _limiter.check(bucket, client, limit, window_seconds)

    return dep
