from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass

from .models import ManualClock

CACHE_MISS = object()
NEGATIVE_SENTINEL = object()


@dataclass
class _Entry:
    value: object
    expires_at: float
    is_negative: bool


class LocalCache:
    """Per-node bounded LRU + TTL cache with positive and negative entries."""

    def __init__(
        self,
        clock: ManualClock,
        *,
        capacity: int = 256,
        positive_ttl: float = 60.0,
        negative_ttl: float = 10.0,
    ) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        if positive_ttl <= 0 or negative_ttl <= 0:
            raise ValueError("TTL values must be positive")
        self.clock = clock
        self.capacity = capacity
        self.positive_ttl = float(positive_ttl)
        self.negative_ttl = float(negative_ttl)
        self._entries: OrderedDict[object, _Entry] = OrderedDict()
        self.hits = 0
        self.misses = 0
        self.negative_hits = 0

    def get(self, key: object) -> object:
        entry = self._entries.get(key)
        if entry is None:
            self.misses += 1
            return CACHE_MISS
        if self.clock.now() > entry.expires_at:
            self._entries.pop(key, None)
            self.misses += 1
            return CACHE_MISS
        self._entries.move_to_end(key)
        self.hits += 1
        if entry.is_negative:
            self.negative_hits += 1
            return NEGATIVE_SENTINEL
        return entry.value

    def set_positive(self, key: object, value: object) -> None:
        self._put(key, _Entry(value=value, expires_at=self.clock.now() + self.positive_ttl, is_negative=False))

    def set_negative(self, key: object) -> None:
        self._put(key, _Entry(value=None, expires_at=self.clock.now() + self.positive_ttl, is_negative=True))

    def _put(self, key: object, entry: _Entry) -> None:
        if key in self._entries:
            self._entries.move_to_end(key)
        self._entries[key] = entry
        while len(self._entries) > self.capacity:
            self._entries.popitem(last=False)

    def delete(self, key: object) -> bool:
        return self._entries.pop(key, None) is not None

    def invalidate_prefix(self, prefix: str) -> int:
        to_remove = [k for k in self._entries if isinstance(k, str) and k.startswith(prefix)]
        for k in to_remove:
            self._entries.pop(k, None)
        return len(to_remove)

    def clear(self) -> None:
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)
