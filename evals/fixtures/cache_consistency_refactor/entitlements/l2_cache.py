from __future__ import annotations

from dataclasses import dataclass

from .models import ManualClock

L2_MISS = object()
L2_NEGATIVE = object()


@dataclass
class _SharedEntry:
    value: object
    expires_at: float
    revision: int
    is_negative: bool


class SharedCache:
    """Cluster-shared TTL cache sitting between service nodes and BackingStore."""

    def __init__(
        self,
        clock: ManualClock,
        *,
        positive_ttl: float = 120.0,
        negative_ttl: float = 15.0,
    ) -> None:
        if positive_ttl <= 0 or negative_ttl <= 0:
            raise ValueError("TTL values must be positive")
        self.clock = clock
        self.positive_ttl = float(positive_ttl)
        self.negative_ttl = float(negative_ttl)
        self._data: dict[object, _SharedEntry] = {}
        self.hits = 0
        self.misses = 0
        self.writes = 0
        self.invalidations = 0

    def get(self, key: object) -> tuple[object, int]:
        entry = self._data.get(key)
        if entry is None:
            self.misses += 1
            return L2_MISS, -1
        if self.clock.now() > entry.expires_at:
            self._data.pop(key, None)
            self.misses += 1
            return L2_MISS, -1
        self.hits += 1
        if entry.is_negative:
            return L2_NEGATIVE, entry.revision
        return entry.value, entry.revision

    def set_positive(self, key: object, value: object, *, revision: int = 0) -> None:
        self.writes += 1
        self._data[key] = _SharedEntry(
            value=value,
            expires_at=self.clock.now() + self.positive_ttl,
            revision=revision,
            is_negative=False,
        )

    def set_negative(self, key: object, *, revision: int = 0) -> None:
        self.writes += 1
        self._data[key] = _SharedEntry(
            value=None,
            expires_at=self.clock.now() + self.negative_ttl,
            revision=revision,
            is_negative=True,
        )

    def delete(self, key: object) -> bool:
        removed = self._data.pop(key, None) is not None
        if removed:
            self.invalidations += 1
        return removed

    def invalidate_prefix(self, prefix: str) -> int:
        to_remove = [k for k in self._data if isinstance(k, str) and k.startswith(prefix)]
        for k in to_remove:
            self._data.pop(k, None)
        self.invalidations += len(to_remove)
        return len(to_remove)

    def keys(self) -> list[object]:
        return list(self._data.keys())
