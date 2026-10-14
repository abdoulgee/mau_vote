"""Fixed-window rate limiting.

Redis-backed in production so limits are shared across API workers. The
in-memory backend exists only for local development and tests (config
validation refuses to start production without Redis).

Choose keys carefully: many students share one public IP (campus Wi-Fi, mobile
CGNAT), so per-IP limits must be generous and per-account / per-matric limits
strict.
"""

import threading
import time
from functools import lru_cache
from typing import Protocol

import redis

from app.core.config import get_settings
from app.core.errors import AppError


class RateLimiter(Protocol):
    def hit(self, key: str, limit: int, window_seconds: int) -> bool:
        """Count one event; return False if the limit is exceeded."""
        ...


class RedisRateLimiter:
    def __init__(self, url: str) -> None:
        self._redis = redis.Redis.from_url(url)

    def hit(self, key: str, limit: int, window_seconds: int) -> bool:
        bucket = f"rl:{key}:{int(time.time() // window_seconds)}"
        pipe = self._redis.pipeline()
        pipe.incr(bucket)
        pipe.expire(bucket, window_seconds, nx=True)
        count, _ = pipe.execute()
        return int(count) <= limit


class MemoryRateLimiter:
    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: int) -> bool:
        bucket = f"{key}:{int(time.time() // window_seconds)}"
        with self._lock:
            self._counts[bucket] = self._counts.get(bucket, 0) + 1
            return self._counts[bucket] <= limit

    def clear(self) -> None:
        with self._lock:
            self._counts.clear()


@lru_cache
def get_rate_limiter() -> RateLimiter:
    url = get_settings().redis_url
    return RedisRateLimiter(url) if url else MemoryRateLimiter()


def enforce(key: str, limit: int, window_seconds: int) -> None:
    limit = max(1, int(limit * get_settings().rate_limit_multiplier))
    if not get_rate_limiter().hit(key, limit, window_seconds):
        raise AppError(
            429,
            "RATE_LIMITED",
            "Too many attempts. Please wait a moment and try again.",
            headers={"Retry-After": str(window_seconds)},
        )
