from __future__ import annotations


class LedgerApiError(Exception):
    """Base error for ledger_api operations."""


class ValidationError(LedgerApiError, ValueError):
    """Raised when input payload or monetary value fails validation."""


class IdempotencyConflictError(LedgerApiError):
    """Raised when an idempotency key is reused with different parameters."""


class ChargeNotFoundError(LedgerApiError, KeyError):
    """Raised when a charge cannot be found for the requested tenant."""
