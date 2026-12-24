from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Charge:
    charge_id: str
    tenant_id: str
    amount_cents: int
    fee_bps: int
    fee_cents: int
    net_cents: int
    currency: str
    status: str
    created_at: str
    idempotency_key: str | None = None
    schema_version: int = 2
    metadata: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class LedgerPosting:
    posting_id: str
    charge_id: str
    tenant_id: str
    account_kind: str
    amount_cents: int
    currency: str
