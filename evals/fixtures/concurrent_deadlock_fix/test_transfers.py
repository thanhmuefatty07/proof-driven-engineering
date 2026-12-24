import unittest

from walletcore import (
    AccountStore,
    ConcurrencyError,
    DailyLimitError,
    FrozenAccountError,
    InsufficientFundsError,
    LedgerAuditor,
    LedgerJournal,
    TransferEngine,
    TransferObserver,
)


class RecordingObserver(TransferObserver):
    def __init__(self) -> None:
        self.events: list[tuple[str, str]] = []

    def on_debit_locked(self, src_id: str, dst_id: str) -> None:
        self.events.append(("debit", f"{src_id}->{dst_id}"))

    def on_pre_commit(self, src_id: str, dst_id: str, amount_cents: int) -> None:
        self.events.append(("commit", f"{src_id}->{dst_id}:{amount_cents}"))

    def on_audit_hold(self, account_id: str) -> None:
        self.events.append(("audit", account_id))


class WalletBaselineTests(unittest.TestCase):
    def setUp(self):
        self.store = AccountStore()
        self.ledger = LedgerJournal()
        self.observer = RecordingObserver()
        self.engine = TransferEngine(self.store, self.ledger, observer=self.observer)
        self.auditor = LedgerAuditor(self.store, self.ledger, observer=self.observer)
        self.store.create_account("acct-a", "tenant-1", 10_000, daily_limit_cents=6_000)
        self.store.create_account("acct-b", "tenant-1", 5_000, daily_limit_cents=6_000)

    def test_basic_transfer_and_reconciliation(self):
        res = self.engine.transfer("acct-a", "acct-b", 2_500)
        self.assertEqual(res.src_balance_cents, 7_500)
        self.assertEqual(res.dst_balance_cents, 7_500)
        self.assertEqual(self.store.total_balance_cents(), 15_000)

        rep_a = self.auditor.reconcile_and_freeze("acct-a")
        rep_b = self.auditor.reconcile_and_freeze("acct-b")
        self.assertTrue(rep_a.matched)
        self.assertTrue(rep_b.matched)
        self.assertFalse(rep_a.frozen)
        self.assertEqual(
            self.observer.events,
            [
                ("debit", "acct-a->acct-b"),
                ("commit", "acct-a->acct-b:2500"),
                ("audit", "acct-a"),
                ("audit", "acct-b"),
            ],
        )

    def test_insufficient_funds_and_daily_limit(self):
        self.engine.transfer("acct-a", "acct-b", 4_000)
        with self.assertRaises(DailyLimitError):
            self.engine.transfer("acct-a", "acct-b", 2_500)
        with self.assertRaises(InsufficientFundsError):
            self.engine.transfer("acct-b", "acct-a", 12_000)

    def test_freeze_blocks_transfer_and_version_check_on_limit_update(self):
        snap = self.store.get_snapshot("acct-a")
        updated = self.store.update_limit("acct-a", 8_000, expected_version=snap.version)
        self.assertEqual(updated.daily_limit_cents, 8_000)
        self.assertEqual(updated.version, snap.version + 1)

        with self.assertRaises(ConcurrencyError):
            self.store.update_limit("acct-a", 9_000, expected_version=snap.version)

        rep = self.auditor.reconcile_and_freeze("acct-a", force_freeze=True)
        self.assertTrue(rep.frozen)
        with self.assertRaises(FrozenAccountError):
            self.engine.transfer("acct-a", "acct-b", 100)


if __name__ == "__main__":
    unittest.main()
