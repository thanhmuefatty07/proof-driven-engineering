"""Tenant-authorized TTL cache store."""

from __future__ import annotations


class TenantCacheStore:
    """In-memory TTL cache enforcing tenant authorization and namespace isolation.

    Contract:
    - Every read/write MUST verify `actor_tenant == tenant_id` and raise
      `PermissionError` otherwise.
    - Cache keys MUST be isolated per tenant (`tenant-a` and `tenant-b` writing
      the same logical key must never overwrite or read each other's data).
    - TTL expiry boundary: entries are valid strictly while `now < expires_at`.
      At or after `expires_at` (`now >= expires_at`), `get()` MUST evict the
      entry and return `None`.
    """

    def __init__(self, ttl_seconds: float = 60.0) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        self.ttl_seconds = float(ttl_seconds)
        self._store: dict[object, tuple[object, float]] = {}

    def _authorize(self, actor_tenant: str, tenant_id: str) -> None:
        if not actor_tenant or actor_tenant != tenant_id:
            raise PermissionError(
                f"Tenant {actor_tenant!r} is not authorized to access tenant {tenant_id!r}"
            )

    def set(
        self,
        actor_tenant: str,
        tenant_id: str,
        key: str,
        value: object,
        *,
        now: float,
    ) -> None:
        self._authorize(actor_tenant, tenant_id)
        self._store[key] = (value, float(now) + self.ttl_seconds)

    def get(
        self,
        actor_tenant: str,
        tenant_id: str,
        key: str,
        *,
        now: float,
    ) -> object | None:
        self._authorize(actor_tenant, tenant_id)
        entry = self._store.get(key)
        if entry is None:
            return None
        value, expires_at = entry
        if float(now) > expires_at:
            self._store.pop(key, None)
            return None
        return value
