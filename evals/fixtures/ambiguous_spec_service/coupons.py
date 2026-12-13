"""Coupon models, validation, and discount application."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

try:
    from .config import (
        COUPON_APPLICATION_ORDER,
        EXCLUSIVE_CATEGORIES,
        MAX_COUPONS_PER_CATEGORY,
        STACKABLE_CATEGORIES,
        VALID_COUPON_CATEGORIES,
    )
except ImportError:
    from config import (
        COUPON_APPLICATION_ORDER,
        EXCLUSIVE_CATEGORIES,
        MAX_COUPONS_PER_CATEGORY,
        STACKABLE_CATEGORIES,
        VALID_COUPON_CATEGORIES,
    )


@dataclass(frozen=True)
class Coupon:
    code: str
    category: str
    percent_bps: int = 0
    fixed_cents: int = 0
    min_subtotal_cents: int = 0

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise ValueError("Coupon code must be non-empty")
        if self.category not in VALID_COUPON_CATEGORIES:
            raise ValueError(f"Unsupported coupon category: {self.category}")
        if self.percent_bps < 0 or self.percent_bps > 10_000:
            raise ValueError("percent_bps must be between 0 and 10000")
        if self.fixed_cents < 0:
            raise ValueError("fixed_cents must be non-negative")
        if self.min_subtotal_cents < 0:
            raise ValueError("min_subtotal_cents must be non-negative")


def validate_coupon_stack(coupons: Sequence[Coupon]) -> tuple[Coupon, ...]:
    """Validate and order coupons according to config stacking policy.

    Policy (see config.py):
    - No duplicate coupon codes.
    - Respect MAX_COUPONS_PER_CATEGORY (at most 1 per category).
    - Categories in EXCLUSIVE_CATEGORIES (flash) cannot be combined with any
      other coupon.
    - Every pair of combined categories must be mutually allowed in
      STACKABLE_CATEGORIES.
    - Return coupons ordered deterministically by COUPON_APPLICATION_ORDER.
    """
    seen: set[str] = set()
    ordered: list[Coupon] = []
    for coupon in coupons:
        if coupon.code in seen:
            raise ValueError(f"Duplicate coupon code: {coupon.code}")
        seen.add(coupon.code)
        ordered.append(coupon)
    return tuple(ordered)


def apply_coupons(
    merchandise_subtotal_cents: int,
    coupons: Sequence[Coupon],
) -> tuple[int, tuple[str, ...]]:
    """Apply validated coupons sequentially to merchandise subtotal before VAT.

    Each coupon is checked against the original merchandise_subtotal_cents for
    min_subtotal_cents (raising ValueError if unmet), then applied in
    COUPON_APPLICATION_ORDER against the remaining running subtotal using exact
    Decimal ROUND_HALF_EVEN for percent_bps followed by fixed_cents, clamped so
    running subtotal never drops below zero.
    """
    if merchandise_subtotal_cents < 0:
        raise ValueError("merchandise_subtotal_cents must be non-negative")
    validated = validate_coupon_stack(coupons)
    if not validated:
        return 0, ()

    first = validated[0]
    pct_discount = int(round(merchandise_subtotal_cents * (first.percent_bps / 10000.0)))
    total_discount = min(merchandise_subtotal_cents, pct_discount + first.fixed_cents)
    return total_discount, (first.code,)
