from __future__ import annotations

from dataclasses import dataclass

from .accounts import AccountStore
from .errors import (
    DailyLimitError,
    FrozenAccountError,
    InsufficientFundsError,
    InvalidTransferError,
)
from .ledger import LedgerJournal


class TransferObserver:
    """Lifecycle hooks for telemetry and audit instrumentation."""

    def on_debit_locked(self, src_id: str, dst_id: str) -> None:
        return None

    def on_pre_commit(self, src_id: str, dst_id: str, amount_cents: int) -> None:
        return None

    def on_audit_hold(self, account_id: str) -> None:
        return None


@dataclass(frozen=True)
class TransferResult:
    seq: int
    src_id: str
    dst_id: str
    amount_cents: int
    src_balance_cents: int
    dst_balance_cents: int
    src_version: int
    dst_version: int


class TransferEngine:
    """Executes transfers between accounts and appends journal entries."""

    def __init__(
        self,
        store: AccountStore,
        ledger: LedgerJournal,
        *,
        observer: TransferObserver | None = None,
    ) -> None:
        self.store = store
        self.ledger = ledger
        self.observer = observer if observer is not None else TransferObserver()

    def transfer(
        self,
        src_id: str,
        dst_id: str,
        amount_cents: int,
        *,
        day_key: str = "2026-01-01",
    ) -> TransferResult:
        if src_id == dst_id:
            raise InvalidTransferError("Source and destination accounts must differ")
        if not isinstance(amount_cents, int) or isinstance(amount_cents, bool) or amount_cents <= 0:
            raise InvalidTransferError("Transfer amount_cents must be a positive integer")

        src_snap = self.store.get_snapshot(src_id)
        dst_snap = self.store.get_snapshot(dst_id)
        if src_snap.frozen:
            raise FrozenAccountError(f"Source account {src_id} is frozen")
        if dst_snap.frozen:
            raise FrozenAccountError(f"Destination account {dst_id} is frozen")
        if src_snap.balance_cents < amount_cents:
            raise InsufficientFundsError(
                f"Account {src_id} has {src_snap.balance_cents} cents, needs {amount_cents}"
            )
        spent_today = self.ledger.daily_debit_total(src_id, day_key)
        if spent_today + amount_cents > src_snap.daily_limit_cents:
            raise DailyLimitError(
                f"Transfer of {amount_cents} exceeds daily limit {src_snap.daily_limit_cents} for {src_id}"
            )

        src = self.store.get_record(src_id)
        dst = self.store.get_record(dst_id)

        with src.lock:
            self.observer.on_debit_locked(src_id, dst_id)
            with dst.lock:
                self.observer.on_pre_commit(src_id, dst_id, amount_cents)
                src.balance_cents -= amount_cents
                dst.balance_cents += amount_cents
                entry = self.ledger.append("transfer", src_id, dst_id, amount_cents, day_key=day_key)
                return TransferResult(
                    seq=entry.seq,
                    src_id=src_id,
                    dst_id=dst_id,
                    amount_cents=amount_cents,
                    src_balance_cents=src.balance_cents,
                    dst_balance_cents=dst.balance_cents,
                    src_version=src.version,
                    dst_version=dst.version,
                )
