from __future__ import annotations

from .l1_cache import CACHE_MISS, NEGATIVE_SENTINEL, LocalCache
from .l2_cache import L2_MISS, L2_NEGATIVE, SharedCache
from .models import EntitlementRecord, ManualClock
from .store import BackingStore


class EntitlementService:
    """Multi-layer read-through / write-through entitlement lookup service."""

    def __init__(
        self,
        store: BackingStore,
        l2: SharedCache,
        *,
        node_id: str = "node-1",
        clock: ManualClock | None = None,
        l1_capacity: int = 256,
        positive_ttl: float = 60.0,
        negative_ttl: float = 10.0,
    ) -> None:
        self.store = store
        self.l2 = l2
        self.node_id = node_id
        self.clock = clock if clock is not None else l2.clock
        self.l1 = LocalCache(
            self.clock,
            capacity=l1_capacity,
            positive_ttl=positive_ttl,
            negative_ttl=negative_ttl,
        )

    def _l1_key(self, tenant_id: str, key: str) -> str:
        return f"{tenant_id}:{key}"

    def _l2_key(self, tenant_id: str, key: str) -> str:
        return f"ent:{key}"

    def get(self, tenant_id: str, key: str) -> dict[str, object] | None:
        l1_key = self._l1_key(tenant_id, key)
        l1_val = self.l1.get(l1_key)
        if l1_val is NEGATIVE_SENTINEL:
            return None
        if l1_val is not CACHE_MISS:
            assert isinstance(l1_val, EntitlementRecord)
            return l1_val.flags

        l2_key = self._l2_key(tenant_id, key)
        l2_val, _rev = self.l2.get(l2_key)
        if l2_val is L2_NEGATIVE:
            self.l1.set_negative(l1_key)
            return None
        if l2_val is not L2_MISS:
            assert isinstance(l2_val, EntitlementRecord)
            self.l1.set_positive(l1_key, l2_val)
            return l2_val.flags

        record = self.store.read(tenant_id, key)
        if record is None:
            self.l2.set_negative(l2_key, revision=self.store.current_revision())
            self.l1.set_negative(l1_key)
            return None

        self.l2.set_positive(l2_key, record, revision=record.revision)
        self.l1.set_positive(l1_key, record)
        return record.flags

    def put(self, tenant_id: str, key: str, flags: dict[str, object]) -> EntitlementRecord:
        record = self.store.write(tenant_id, key, flags)
        self.l1.set_positive(self._l1_key(tenant_id, key), record)
        return record

    def delete(self, tenant_id: str, key: str) -> bool:
        existed, _rev = self.store.delete(tenant_id, key)
        self.l1.delete(self._l1_key(tenant_id, key))
        return existed

    def invalidate_tenant(self, tenant_id: str) -> int:
        self.store.bump_tenant_epoch(tenant_id)
        return self.l1.invalidate_prefix(tenant_id)
