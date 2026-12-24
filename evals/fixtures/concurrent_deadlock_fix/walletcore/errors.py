from __future__ import annotations


class WalletError(Exception):
    """Base error for walletcore operations."""


class AccountNotFoundError(WalletError, KeyError):
    """Raised when a referenced account does not exist."""


class ConcurrencyError(WalletError):
    """Raised when an optimistic concurrency version check fails."""


class FrozenAccountError(WalletError):
    """Raised when a transfer involves a frozen account."""


class InsufficientFundsError(WalletError):
    """Raised when an account lacks funds for a debit."""


class DailyLimitError(WalletError):
    """Raised when a transfer would exceed the account daily debit limit."""


class InvalidTransferError(WalletError, ValueError):
    """Raised when transfer parameters violate basic invariants."""
