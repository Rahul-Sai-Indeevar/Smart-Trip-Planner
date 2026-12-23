"""Small bounded in-process TTL cache for static public catalogue reads."""

from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable
from threading import Lock
from typing import Any

_MISSING = object()


class TTLCache:
    """Thread-safe bounded TTL cache with single-entry load coalescing.

    Expired entries are removed lazily on access. A TTL of zero or less disables
    caching so callers always invoke the loader. Cache misses use one load lock
    to prevent a stampede of identical database queries; hits never block.
    """

    def __init__(
        self,
        max_entries: int,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_entries < 1:
            raise ValueError("max_entries must be at least 1")
        self._max_entries = max_entries
        self._clock = clock
        self._entries: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = Lock()
        self._load_lock = Lock()

    def get(self, key: str, default: Any = None) -> Any:
        now = self._clock()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return default
            expires_at, value = entry
            if now >= expires_at:
                del self._entries[key]
                return default
            self._entries.move_to_end(key)
            return value

    def set(self, key: str, value: Any, ttl_seconds: float) -> None:
        if ttl_seconds <= 0:
            with self._lock:
                self._entries.pop(key, None)
            return
        expires_at = self._clock() + ttl_seconds
        with self._lock:
            self._entries[key] = (expires_at, value)
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)

    def get_or_load(
        self,
        key: str,
        loader: Callable[[], Any],
        ttl_seconds: float,
    ) -> Any:
        if ttl_seconds <= 0:
            return loader()
        cached = self.get(key, _MISSING)
        if cached is not _MISSING:
            return cached
        with self._load_lock:
            cached = self.get(key, _MISSING)
            if cached is not _MISSING:
                return cached
            value = loader()
            self.set(key, value, ttl_seconds)
            return value

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def __len__(self) -> int:
        now = self._clock()
        with self._lock:
            expired = [
                key
                for key, (expires_at, _value) in self._entries.items()
                if now >= expires_at
            ]
            for key in expired:
                del self._entries[key]
            return len(self._entries)
