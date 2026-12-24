from __future__ import annotations

from decimal import Decimal
from typing import Sequence

from .service import ChargeService

REQUIRED_V1_KEYS = ("schema_version", "charge_id", "tenant_id", "amount", "currency", "status", "created_at")


def run_legacy_billing_batch(
    service: ChargeService,
    tenant_id: str,
    items: Sequence[tuple[str, str]],
) -> dict[str, object]:
    """Legacy v1 caller contract consumed by downstream billing pipelines."""
    created_ids: list[str] = []
    totals_by_currency: dict[str, Decimal] = {}

    for amount_str, currency in items:
        created = service.create_charge_v1(tenant_id, amount_str, currency)
        for key in REQUIRED_V1_KEYS:
            if key not in created:
                raise KeyError(f"v1 response missing required key: {key}")
        if created["schema_version"] != 1:
            raise ValueError(f"Expected schema_version=1, got {created['schema_version']!r}")
        fetched = service.get_charge_v1(tenant_id, str(created["charge_id"]))
        if fetched["amount"] != created["amount"]:
            raise ValueError(f"Roundtrip amount mismatch: {fetched['amount']!r} != {created['amount']!r}")
        created_ids.append(str(created["charge_id"]))
        totals_by_currency[currency] = totals_by_currency.get(currency, Decimal("0.00")) + Decimal(
            str(fetched["amount"])
        )

    return {
        "tenant_id": tenant_id,
        "charge_ids": created_ids,
        "totals": {cur: f"{amt:.2f}" for cur, amt in sorted(totals_by_currency.items())},
    }
