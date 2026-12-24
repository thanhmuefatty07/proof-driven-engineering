from __future__ import annotations

import hashlib
import json
from typing import Mapping

from .errors import ValidationError
from .models import Charge, LedgerPosting
from .money import calculate_fee_cents, parse_amount_to_cents
from .repository import ChargeRepository
from .serializers import serialize_charge_v1

VALID_CURRENCIES = frozenset({"USD", "EUR", "GBP", "JPY"})


class ChargeService:
    """Dual-version charge creation and retrieval service."""

    def __init__(self, repository: ChargeRepository) -> None:
        self.repository = repository
        self._seq = 0

    def _next_id(self) -> str:
        self._seq += 1
        return f"chg-{self._seq:06d}"

    def _payload_hash(
        self,
        tenant_id: str,
        amount_cents: int,
        currency: str,
        fee_bps: int,
        metadata: tuple[tuple[str, str], ...],
    ) -> str:
        raw = json.dumps(
            {
                "tenant_id": tenant_id,
                "amount_cents": amount_cents,
                "currency": currency,
                "fee_bps": fee_bps,
                "metadata": list(metadata),
            },
            sort_keys=True,
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def create_charge_v1(
        self,
        tenant_id: str,
        amount_str: str,
        currency: str,
        *,
        charge_id: str | None = None,
        created_at: str = "2026-01-01T00:00:00Z",
    ) -> dict[str, object]:
        amount_cents = parse_amount_to_cents(amount_str)
        charge = self.create_charge_v2(
            tenant_id=tenant_id,
            amount_cents=amount_cents,
            currency=currency,
            fee_bps=0,
            charge_id=charge_id,
            created_at=created_at,
            schema_version=1,
        )
        return serialize_charge_v1(charge)

    def get_charge_v1(self, tenant_id: str, charge_id: str) -> dict[str, object]:
        charge = self.repository.get_charge(tenant_id, charge_id)
        return serialize_charge_v1(charge)

    def create_charge_v2(
        self,
        tenant_id: str,
        amount_cents: int,
        currency: str,
        *,
        fee_bps: int = 0,
        idempotency_key: str | None = None,
        metadata: Mapping[str, str] | None = None,
        charge_id: str | None = None,
        created_at: str = "2026-01-01T00:00:00Z",
        schema_version: int = 2,
    ) -> Charge:
        if not tenant_id.strip():
            raise ValidationError("tenant_id must be non-empty")
        if currency not in VALID_CURRENCIES:
            raise ValidationError(f"Unsupported currency: {currency!r}")
        if not isinstance(amount_cents, int) or isinstance(amount_cents, bool) or amount_cents <= 0:
            raise ValidationError("amount_cents must be a positive integer")
        fee_cents = calculate_fee_cents(amount_cents, fee_bps)
        net_cents = amount_cents - fee_cents
        meta_tuple = tuple(sorted((str(k), str(v)) for k, v in (metadata or {}).items()))

        payload_hash: str | None = None
        if idempotency_key is not None:
            if not idempotency_key.strip():
                raise ValidationError("idempotency_key must be non-empty when provided")
            payload_hash = self._payload_hash(tenant_id, amount_cents, currency, fee_bps, meta_tuple)
            existing = self.repository.lookup_idempotency(tenant_id, idempotency_key)
            if existing is not None:
                _stored_hash, existing_charge_id = existing
                return self.repository.get_charge(tenant_id, existing_charge_id)

        cid = charge_id or self._next_id()
        charge = Charge(
            charge_id=cid,
            tenant_id=tenant_id,
            amount_cents=amount_cents,
            fee_bps=fee_bps,
            fee_cents=fee_cents,
            net_cents=net_cents,
            currency=currency,
            status="captured",
            created_at=created_at,
            idempotency_key=idempotency_key,
            schema_version=schema_version,
            metadata=meta_tuple,
        )
        postings = (
            LedgerPosting(
                posting_id=f"{cid}:gross",
                charge_id=cid,
                tenant_id=tenant_id,
                account_kind="receivable",
                amount_cents=amount_cents,
                currency=currency,
            ),
            LedgerPosting(
                posting_id=f"{cid}:fee",
                charge_id=cid,
                tenant_id=tenant_id,
                account_kind="platform_fee",
                amount_cents=-fee_cents,
                currency=currency,
            ),
            LedgerPosting(
                posting_id=f"{cid}:net",
                charge_id=cid,
                tenant_id=tenant_id,
                account_kind="merchant_payable",
                amount_cents=-net_cents,
                currency=currency,
            ),
        )
        return self.repository.insert_charge_with_postings(
            charge,
            postings,
            payload_hash=payload_hash,
        )

    def get_charge_v2(self, tenant_id: str, charge_id: str) -> Charge:
        return self.repository.get_charge(tenant_id, charge_id)
