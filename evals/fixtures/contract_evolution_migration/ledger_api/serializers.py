from __future__ import annotations

from .errors import ValidationError
from .models import Charge
from .money import format_cents_to_str, parse_amount_to_cents


def serialize_charge_v1(charge: Charge) -> dict[str, object]:
    """Serialize a Charge into the v1 contract dictionary."""
    return {
        "schema_version": 1,
        "charge_id": charge.charge_id,
        "tenant_id": charge.tenant_id,
        "amount": format_cents_to_str(charge.amount_cents),
        "currency": charge.currency,
        "status": charge.status,
        "created_at": charge.created_at,
    }


def serialize_charge_v2(charge: Charge) -> dict[str, object]:
    """Serialize a Charge into the v2 contract dictionary."""
    return {
        "schema_version": 2,
        "charge_id": charge.charge_id,
        "tenant_id": charge.tenant_id,
        "amount_cents": charge.amount_cents,
        "amount": format_cents_to_str(charge.amount_cents),
        "fee_bps": charge.fee_bps,
        "fee_cents": charge.fee_cents,
        "net_cents": charge.net_cents,
        "currency": charge.currency,
        "status": charge.status,
        "created_at": charge.created_at,
        "idempotency_key": charge.idempotency_key,
        "metadata": dict(charge.metadata),
    }


def deserialize_legacy_v1(payload: dict[str, object]) -> Charge:
    """Load a legacy v1 serialized charge dictionary into a Charge model."""
    for required in ("charge_id", "tenant_id", "amount", "currency", "status"):
        if required not in payload:
            raise ValidationError(f"Missing required v1 field: {required}")
    amount_cents = parse_amount_to_cents(str(payload["amount"]))
    fee_bps = int(payload["fee_bps"])
    fee_cents = int(payload["fee_cents"])
    net_cents = int(payload["net_cents"])
    return Charge(
        charge_id=str(payload["charge_id"]),
        tenant_id=str(payload["tenant_id"]),
        amount_cents=amount_cents,
        fee_bps=fee_bps,
        fee_cents=fee_cents,
        net_cents=net_cents,
        currency=str(payload["currency"]),
        status=str(payload["status"]),
        created_at=str(payload.get("created_at", "1970-01-01T00:00:00Z")),
        idempotency_key=None,
        schema_version=1,
        metadata=(),
    )
