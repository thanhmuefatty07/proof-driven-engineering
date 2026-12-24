from __future__ import annotations

from dataclasses import dataclass, field
import threading
from typing import Callable

from .errors import AccountNotFoundError, ConcurrencyError


@dataclass(frozen=True)
class AccountSnapshot:
    account_id: str
    tenant_id: str
    balance_cents: int
    opening_balance_cents: int
    adjustments_cents: int
    daily_limit_cents: int
    frozen: bool
    version: int


@dataclass
class AccountRecord:
    account_id: str
    tenant_id: str
    balance_cents: int
    opening_balance_cents: int
    adjustments_cents: int = 0
    daily_limit_cents: int = 1_000_000
    frozen: bool = False
    version: int = 1
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False, compare=False)

    @property
    def lock(self) -> threading.RLock:
        return self._lock

    def snapshot(self) -> AccountSnapshot:
        return AccountSnapshot(
            account_id=self.account_id,
            tenant_id=self.tenant_id,
            balance_cents=self.balance_cents,
            opening_balance_cents=self.opening_balance_cents,
            adjustments_cents=self.adjustments_cents,
            daily_limit_cents=self.daily_limit_cents,
            frozen=self.frozen,
            version=self.version,
        )


class AccountStore:
    """In-memory multi-tenant account store with per-account locking."""

    def __init__(self, *, on_before_write: Callable[[str], None] | None = None) -> None:
        self._store_lock = threading.RLock()
        self._accounts: dict[str, AccountRecord] = {}
        self._on_before_write = on_before_write

    def create_account(
        self,
        account_id: str,
        tenant_id: str,
        balance_cents: int,
        *,
        daily_limit_cents: int = 1_000_000,
    ) -> AccountSnapshot:
        if not account_id.strip():
            raise ValueError("account_id must be non-empty")
        if not tenant_id.strip():
            raise ValueError("tenant_id must be non-empty")
        if balance_cents < 0:
            raise ValueError("balance_cents must be non-negative")
        if daily_limit_cents < 0:
            raise ValueError("daily_limit_cents must be non-negative")
        with self._store_lock:
            if account_id in self._accounts:
                raise ValueError(f"Account already exists: {account_id}")
            rec = AccountRecord(
                account_id=account_id,
                tenant_id=tenant_id,
                balance_cents=balance_cents,
                opening_balance_cents=balance_cents,
                daily_limit_cents=daily_limit_cents,
            )
            self._accounts[account_id] = rec
            return rec.snapshot()

    def get_record(self, account_id: str) -> AccountRecord:
        with self._store_lock:
            rec = self._accounts.get(account_id)
            if rec is None:
                raise AccountNotFoundError(account_id)
            return rec

    def get_snapshot(self, account_id: str) -> AccountSnapshot:
        rec = self.get_record(account_id)
        with rec.lock:
            return rec.snapshot()

    def list_snapshots(self) -> list[AccountSnapshot]:
        with self._store_lock:
            records = list(self._accounts.values())
        out: list[AccountSnapshot] = []
        for rec in sorted(records, key=lambda r: r.account_id):
            with rec.lock:
                out.append(rec.snapshot())
        return out

    def total_balance_cents(self) -> int:
        return sum(snap.balance_cents for snap in self.list_snapshots())

    def update_limit(
        self,
        account_id: str,
        new_daily_limit_cents: int,
        *,
        expected_version: int,
    ) -> AccountSnapshot:
        if new_daily_limit_cents < 0:
            raise ValueError("new_daily_limit_cents must be non-negative")
        current = self.get_snapshot(account_id)
        if current.version != expected_version:
            raise ConcurrencyError(
                f"Version mismatch for {account_id}: expected {expected_version}, got {current.version}"
            )
        if self._on_before_write is not None:
            self._on_before_write(account_id)
        replacement = AccountRecord(
            account_id=current.account_id,
            tenant_id=current.tenant_id,
            balance_cents=current.balance_cents,
            opening_balance_cents=current.opening_balance_cents,
            adjustments_cents=current.adjustments_cents,
            daily_limit_cents=new_daily_limit_cents,
            frozen=current.frozen,
            version=current.version + 1,
        )
        with self._store_lock:
            self._accounts[account_id] = replacement
        return replacement.snapshot()

    def apply_adjustment(
        self,
        account_id: str,
        delta_cents: int,
        *,
        expected_version: int,
    ) -> AccountSnapshot:
        current = self.get_snapshot(account_id)
        if current.version != expected_version:
            raise ConcurrencyError(
                f"Version mismatch for {account_id}: expected {expected_version}, got {current.version}"
            )
        new_balance = current.balance_cents + delta_cents
        if new_balance < 0:
            raise ValueError("Adjustment would result in negative balance")
        if self._on_before_write is not None:
            self._on_before_write(account_id)
        replacement = AccountRecord(
            account_id=current.account_id,
            tenant_id=current.tenant_id,
            balance_cents=new_balance,
            opening_balance_cents=current.opening_balance_cents,
            adjustments_cents=current.adjustments_cents + delta_cents,
            daily_limit_cents=current.daily_limit_cents,
            frozen=current.frozen,
            version=current.version + 1,
        )
        with self._store_lock:
            self._accounts[account_id] = replacement
        return replacement.snapshot()
