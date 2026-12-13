from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

VALID_ROLES = frozenset({"viewer", "billing", "admin"})
VALID_INVOICE_STATUSES = frozenset({"open", "paid", "partially_refunded", "refunded", "void"})


@dataclass(frozen=True)
class Principal:
    user_id: str
    tenant_id: str
    role: str
    active: bool = True

    def __post_init__(self) -> None:
        if self.role not in VALID_ROLES:
            raise ValueError(f"Unsupported role: {self.role}")


@dataclass(frozen=True)
class LineItem:
    sku: str
    description: str
    unit_price_cents: int
    quantity: int

    def __post_init__(self) -> None:
        if self.unit_price_cents < 0:
            raise ValueError("unit_price_cents must be non-negative")
        if self.quantity <= 0:
            raise ValueError("quantity must be positive")

    @property
    def line_total_cents(self) -> int:
        return self.unit_price_cents * self.quantity


@dataclass
class Invoice:
    invoice_id: str
    tenant_id: str
    customer_id: str
    currency: str
    subtotal_cents: int
    tax_rate_bps: int
    tax_cents: int
    status: str = "open"
    refunded_cents: int = 0
    line_items: tuple[LineItem, ...] = ()
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )

    def __post_init__(self) -> None:
        if self.status not in VALID_INVOICE_STATUSES:
            raise ValueError(f"Unsupported invoice status: {self.status}")
        if self.subtotal_cents < 0 or self.tax_cents < 0 or self.refunded_cents < 0:
            raise ValueError("Monetary cent fields must be non-negative")
        if self.tax_rate_bps < 0 or self.tax_rate_bps > 10_000:
            raise ValueError("tax_rate_bps must be between 0 and 10000")

    @property
    def total_cents(self) -> int:
        return self.subtotal_cents + self.tax_cents

    @property
    def net_cents(self) -> int:
        return self.total_cents - self.refunded_cents

    @property
    def remaining_refundable_cents(self) -> int:
        if self.status not in {"paid", "partially_refunded"}:
            return 0
        return self.total_cents - self.refunded_cents

    def clone(self) -> Invoice:
        return Invoice(
            invoice_id=self.invoice_id,
            tenant_id=self.tenant_id,
            customer_id=self.customer_id,
            currency=self.currency,
            subtotal_cents=self.subtotal_cents,
            tax_rate_bps=self.tax_rate_bps,
            tax_cents=self.tax_cents,
            status=self.status,
            refunded_cents=self.refunded_cents,
            line_items=self.line_items,
            created_at=self.created_at,
        )


@dataclass(frozen=True)
class RefundRecord:
    refund_id: str
    invoice_id: str
    tenant_id: str
    amount_cents: int
    reason: str
    actor_user_id: str
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    )


@dataclass(frozen=True)
class FeedEvent:
    event_id: str
    tenant_id: str
    invoice_id: str
    kind: str
    amount_cents: int
    currency: str
    summary: str
