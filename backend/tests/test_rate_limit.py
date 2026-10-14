import os
import uuid

import pytest

from app.core.rate_limit import MemoryRateLimiter, RedisRateLimiter

REDIS_URL = os.environ.get("MV_TEST_REDIS_URL")


def _exercise(limiter: MemoryRateLimiter | RedisRateLimiter) -> None:
    key = f"test:{uuid.uuid4()}"
    results = [limiter.hit(key, limit=3, window_seconds=60) for _ in range(5)]
    assert results == [True, True, True, False, False]
    # Keys are independent.
    assert limiter.hit(f"{key}:other", limit=3, window_seconds=60)


def test_memory_limiter() -> None:
    _exercise(MemoryRateLimiter())


@pytest.mark.skipif(not REDIS_URL, reason="set MV_TEST_REDIS_URL to test against Redis")
def test_redis_limiter() -> None:
    _exercise(RedisRateLimiter(REDIS_URL or ""))
