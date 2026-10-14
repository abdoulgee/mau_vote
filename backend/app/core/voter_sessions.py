"""Short-lived voter sessions between check-in and casting the ballot.

The browser holds a random token in an HttpOnly cookie; the server keeps
{election, entitlement or open-mode identity} under the token's SHA-256 for
15 minutes. Splitting check-in from casting means the ballot request carries
only the choices, never the matric number.

Redis in production (shared by all API workers); in-memory for development
and tests.
"""

import json
import threading
import time
from functools import lru_cache
from typing import Any, Protocol

import redis

from app.core.config import get_settings


class VoterSessionStore(Protocol):
    def put(self, key: str, data: dict[str, Any], ttl_seconds: int) -> None: ...
    def get(self, key: str) -> dict[str, Any] | None: ...
    def delete(self, key: str) -> None: ...


class RedisVoterSessionStore:
    def __init__(self, url: str) -> None:
        self._redis = redis.Redis.from_url(url)

    def put(self, key: str, data: dict[str, Any], ttl_seconds: int) -> None:
        self._redis.set(f"voter_session:{key}", json.dumps(data), ex=ttl_seconds)

    def get(self, key: str) -> dict[str, Any] | None:
        raw = self._redis.get(f"voter_session:{key}")
        return json.loads(raw) if raw else None

    def delete(self, key: str) -> None:
        self._redis.delete(f"voter_session:{key}")


class MemoryVoterSessionStore:
    def __init__(self) -> None:
        self._data: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()

    def put(self, key: str, data: dict[str, Any], ttl_seconds: int) -> None:
        with self._lock:
            self._data[key] = (time.monotonic() + ttl_seconds, json.dumps(data))

    def get(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            entry = self._data.get(key)
            if entry is None or entry[0] < time.monotonic():
                self._data.pop(key, None)
                return None
            return json.loads(entry[1])

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


@lru_cache
def get_voter_session_store() -> VoterSessionStore:
    url = get_settings().redis_url
    return RedisVoterSessionStore(url) if url else MemoryVoterSessionStore()
