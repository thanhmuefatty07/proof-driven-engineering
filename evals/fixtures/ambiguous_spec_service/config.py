"""Service configuration and domain policy constants for order pricing & settlement.

Domain policy notes:
- Coupon stacking follows STACKABLE_CATEGORIES, EXCLUSIVE_CATEGORIES, and
  MAX_COUPONS_PER_CATEGORY below.
- Discounts apply to merchandise subtotal before VAT; shipping is tax-exempt.
- Daily settlement cutoff is evaluated in SHOP_TIMEZONE_NAME (Asia/Ho_Chi_Minh,
  UTC+7): orders strictly before 17:00:00 local time settle on that local
  calendar date; orders at or after 17:00:00 local time roll to the next local
  calendar date.
- Exact integer-cent Decimal ROUND_HALF_EVEN arithmetic is used for currency math.
"""

from __future__ import annotations

from datetime import timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

DEFAULT_CURRENCY = "USD"
DEFAULT_VAT_RATE_BPS = 800  # 8.00%

SHIPPING_TAX_EXEMPT = True

SHOP_TIMEZONE_NAME = "Asia/Ho_Chi_Minh"
SHOP_UTC_OFFSET_HOURS = 7
SETTLEMENT_CUTOFF_HOUR = 17
SETTLEMENT_CUTOFF_MINUTE = 0

# Only loyalty <-> seasonal may stack together. flash is strictly exclusive.
STACKABLE_CATEGORIES: dict[str, frozenset[str]] = {
    "loyalty": frozenset({"seasonal"}),
    "seasonal": frozenset({"loyalty"}),
}
EXCLUSIVE_CATEGORIES: frozenset[str] = frozenset({"flash"})
VALID_COUPON_CATEGORIES: frozenset[str] = frozenset({"loyalty", "seasonal", "flash"})

MAX_COUPONS_PER_CATEGORY: dict[str, int] = {
    "loyalty": 1,
    "seasonal": 1,
    "flash": 1,
}

# Deterministic sequential application order on running merchandise subtotal.
COUPON_APPLICATION_ORDER: tuple[str, ...] = ("flash", "seasonal", "loyalty")


def get_shop_timezone() -> tzinfo:
    """Return Asia/Ho_Chi_Minh ZoneInfo with deterministic UTC+7 fallback."""
    try:
        return ZoneInfo(SHOP_TIMEZONE_NAME)
    except Exception:
        return timezone(timedelta(hours=SHOP_UTC_OFFSET_HOURS), name=SHOP_TIMEZONE_NAME)
