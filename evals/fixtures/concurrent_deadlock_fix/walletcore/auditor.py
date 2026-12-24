from __future__ import annotations

from dataclasses import dataclass

from .accounts import AccountStore
from .ledger import LedgerJournal
from .transfers import TransferObserver


@dataclass(frozen=True)
class ReconciliationReport:
    account_id: str
    recorded_balance_cents: int
    expected_balance_cents: int
    matched: bool
    frozen: bool


class LedgerAuditor:
    """Reconciles account balances against the append-only journal."""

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

    def reconcile_and_freeze(
        self,
        account_id: str,
        *,
        freeze_on_mismatch: bool = True,
        force_freeze: bool = False,
    ) -> ReconciliationReport:
        record = self.store.get_record(account_id)
        with self.ledger.lock:
            net_delta = self.ledger.net_transfer_delta(account_id)
            self.observer.on_audit_hold(account_id)
            with record.lock:
                expected = record.opening_balance_cents + record.adjustments_cents + net_delta
                matched = record.balance_cents == expected
                if force_freeze or (freeze_on_mismatch and not matched):
                    record.frozen = True
                return ReconciliationReport(
                    account_id=account_id,
                    recorded_balance_cents=record.balance_cents,
                    expected_balance_cents=expected,
                    matched=matched,
                    frozen=record.frozen,
                )
