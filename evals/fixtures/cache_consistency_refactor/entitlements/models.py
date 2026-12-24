from __future__ import annotations

import copy
from dataclasses import dataclass


class ManualClock:
    """Deterministic clock for TTL and cache expiration tests."""

    def __init__(self, initial_seconds: float = 1_000.0) -> None:
        self._now = float(initial_seconds)

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> float:
        if seconds < 0:
            raise ValueError("Cannot move clock backwards")
        self._now += float(seconds)
        return self._now


@dataclass
class EntitlementRecord:
    tenant_id: str
    key: str
    flags: dict[str, object]
    revision: int
    deleted: bool = False

    def clone(self) -> EntitlementRecord:
        return EntitlementRecord(
            tenant_id=self.tenant_id,
            key=self.key,
            flags=copy.deepcopy(self.flags),
            revision=self.revision,
            deleted=self.deleted,
        )
