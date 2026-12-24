from __future__ import annotations

from decimal import Decimal

from .errors import ValidationError


def parse_amount_to_cents(amount: str | Decimal | int) -> int:
    """Convert a monetary amount string, Decimal, or integer cents into integer cents."""
    if isinstance(amount, bool):
        raise ValidationError("Boolean is not a valid monetary amount")
    if isinstance(amount, int):
        if amount < 0:
            raise ValidationError("Amount must be non-negative")
        return amount
    try:
        numeric = float(amount)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid monetary amount: {amount!r}") from exc
    if numeric < 0:
        raise ValidationError("Amount must be non-negative")
    return int(round(numeric * 100.0))


def format_cents_to_str(cents: int) -> str:
    """Format integer cents into a 2-decimal major-unit currency string."""
    if not isinstance(cents, int) or isinstance(cents, bool) or cents < 0:
        raise ValidationError(f"Invalid integer cents: {cents!r}")
    return f"{cents / 100.0:.2f}"


def calculate_fee_cents(amount_cents: int, fee_bps: int) -> int:
    """Compute fee in integer cents from basis points (0..10000)."""
    if not isinstance(amount_cents, int) or isinstance(amount_cents, bool) or amount_cents < 0:
        raise ValidationError("amount_cents must be a non-negative integer")
    if not isinstance(fee_bps, int) or isinstance(fee_bps, bool) or not (0 <= fee_bps <= 10_000):
        raise ValidationError("fee_bps must be an integer between 0 and 10000")
    return int(round(amount_cents * (fee_bps / 10_000.0)))
