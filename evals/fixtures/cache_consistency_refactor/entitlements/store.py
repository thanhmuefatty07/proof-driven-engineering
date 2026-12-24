from __future__ import annotations

import copy
from typing import Callable

from .models import EntitlementRecord


class BackingStore:
    """Authoritative multi-tenant entitlement backing store."""

    def __init__(
        self,
        *,
        on_after_read: Callable[[str, str, EntitlementRecord | None], None] | None = None,
    ) -> None:
        self._rows: dict[tuple[str, str], EntitlementRecord] = {}
        self._tenant_epochs: dict[str, int] = {}
        self._next_revision = 0
        self.db_reads = 0
        self.db_writes = 0
        self.db_deletes = 0
        self.on_after_read = on_after_read

    def tenant_epoch(self, tenant_id: str) -> int:
        return self._tenant_epochs.get(tenant_id, 0)

    def bump_tenant_epoch(self, tenant_id: str) -> int:
        new_epoch = self._tenant_epochs.get(tenant_id, 0) + 1
        self._tenant_epochs[tenant_id] = new_epoch
        return new_epoch

    def current_revision(self) -> int:
        return self._next_revision

    def read(self, tenant_id: str, key: str) -> EntitlementRecord | None:
        self.db_reads += 1
        rec = self._rows.get((tenant_id, key))
        result = rec.clone() if rec is not None else None
        if self.on_after_read is not None:
            self.on_after_read(tenant_id, key, result)
        return result

    def write(self, tenant_id: str, key: str, flags: dict[str, object]) -> EntitlementRecord:
        if not tenant_id.strip():
            raise ValueError("tenant_id must be non-empty")
        if not key.strip():
            raise ValueError("key must be non-empty")
        self.db_writes += 1
        self._next_revision += 1
        rec = EntitlementRecord(
            tenant_id=tenant_id,
            key=key,
            flags=copy.deepcopy(flags),
            revision=self._next_revision,
            deleted=False,
        )
        self._rows[(tenant_id, key)] = rec
        return rec.clone()

    def delete(self, tenant_id: str, key: str) -> tuple[bool, int]:
        self.db_deletes += 1
        self._next_revision += 1
        existed = (tenant_id, key) in self._rows
        self._rows.pop((tenant_id, key), None)
        return existed, self._next_revision

    def list_tenant_keys(self, tenant_id: str) -> list[str]:
        return sorted(k for (t, k) in self._rows if t == tenant_id)
