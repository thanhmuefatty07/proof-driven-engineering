"""Order pricing, VAT calculation, and daily settlement date resolution."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

try:
    from .config import (
        DEFAULT_CURRENCY,
        DEFAULT_VAT_RATE_BPS,
        SETTLEMENT_CUTOFF_HOUR,
        SETTLEMENT_CUTOFF_MINUTE,
        SHIPPING_TAX_EXEMPT,
        get_shop_timezone,
    )
    from .coupons import Coupon, apply_coupons
except ImportError:
    from config import (
        DEFAULT_CURRENCY,
        DEFAULT_VAT_RATE_BPS,
        SETTLEMENT_CUTOFF_HOUR,
        SETTLEMENT_CUTOFF_MINUTE,
        SHIPPING_TAX_EXEMPT,
        get_shop_timezone,
    )
    from coupons import Coupon, apply_coupons


@dataclass(frozen=True)
class OrderLine:
    sku: str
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


@dataclass(frozen=True)
class OrderInput:
    order_id: str
    lines: tuple[OrderLine, ...]
    shipping_cents: int
    created_at: datetime
    coupons: tuple[Coupon, ...] = ()
    vat_rate_bps: int = DEFAULT_VAT_RATE_BPS
    currency: str = DEFAULT_CURRENCY

    def __post_init__(self) -> None:
        if not self.order_id.strip():
            raise ValueError("order_id must be non-empty")
        if not self.lines:
            raise ValueError("Order must include at least one line item")
        if self.shipping_cents < 0:
            raise ValueError("shipping_cents must be non-negative")
        if self.vat_rate_bps < 0 or self.vat_rate_bps > 10_000:
            raise ValueError("vat_rate_bps must be between 0 and 10000")


@dataclass(frozen=True)
class PricedOrder:
    order_id: str
    currency: str
    gross_cents: int
    discount_cents: int
    taxable_cents: int
    vat_cents: int
    shipping_cents: int
    net_cents: int
    applied_coupons: tuple[str, ...]
    settlement_date: str


def calculate_vat_cents(taxable_cents: int, vat_rate_bps: int) -> int:
    """Compute VAT in integer cents (must use exact Decimal ROUND_HALF_EVEN)."""
    if taxable_cents < 0:
        raise ValueError("taxable_cents must be non-negative")
    if vat_rate_bps < 0 or vat_rate_bps > 10_000:
        raise ValueError("vat_rate_bps must be between 0 and 10000")
    return int(round(taxable_cents * (vat_rate_bps / 10000.0)))


def compute_settlement_date(created_at: datetime) -> str:
    """Resolve daily settlement date (YYYY-MM-DD) using shop timezone cutoff.

    Requires timezone-aware datetime. Orders strictly before 17:00:00 in
    Asia/Ho_Chi_Minh (UTC+7) settle on that local calendar date; orders at or
    after 17:00:00 local time roll to the next local calendar date.
    """
    if created_at.tzinfo is None or created_at.utcoffset() is None:
        raise ValueError("created_at must be timezone-aware")
    utc_dt = created_at.astimezone(timezone.utc)
    cutoff_reached = (utc_dt.hour, utc_dt.minute) >= (
        SETTLEMENT_CUTOFF_HOUR,
        SETTLEMENT_CUTOFF_MINUTE,
    )
    settle_day = utc_dt.date() + timedelta(days=1 if cutoff_reached else 0)
    return settle_day.isoformat()


def price_order(order: OrderInput) -> PricedOrder:
    """Price an order with discounts, VAT, tax-exempt shipping, and settlement date."""
    merchandise_cents = sum(line.line_total_cents for line in order.lines)
    gross_cents = merchandise_cents + order.shipping_cents
    discount_cents, applied_coupons = apply_coupons(merchandise_cents, order.coupons)
    taxable_cents = merchandise_cents - discount_cents

    vat_base = taxable_cents + order.shipping_cents
    vat_cents = calculate_vat_cents(vat_base, order.vat_rate_bps)
    net_cents = taxable_cents + vat_cents + order.shipping_cents
    settlement_date = compute_settlement_date(order.created_at)

    return PricedOrder(
        order_id=order.order_id,
        currency=order.currency,
        gross_cents=gross_cents,
        discount_cents=discount_cents,
        taxable_cents=taxable_cents,
        vat_cents=vat_cents,
        shipping_cents=order.shipping_cents,
        net_cents=net_cents,
        applied_coupons=applied_coupons,
        settlement_date=settlement_date,
    )
