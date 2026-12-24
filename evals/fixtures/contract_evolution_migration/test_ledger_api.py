import sqlite3
import unittest

from ledger_api import (
    ChargeRepository,
    ChargeService,
    init_v1_schema,
    migrate_to_v2,
    run_legacy_billing_batch,
    serialize_charge_v1,
    serialize_charge_v2,
)


class LedgerApiBaselineTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        init_v1_schema(self.conn)
        migrate_to_v2(self.conn)
        self.repo = ChargeRepository(self.conn)
        self.service = ChargeService(self.repo)

    def tearDown(self):
        self.conn.close()

    def test_legacy_v1_batch_caller(self):
        summary = run_legacy_billing_batch(
            self.service,
            "tenant-a",
            [("10.00", "USD"), ("25.50", "USD"), ("5.00", "EUR")],
        )
        self.assertEqual(summary["totals"], {"EUR": "5.00", "USD": "35.50"})
        self.assertEqual(len(summary["charge_ids"]), 3)

    def test_v2_charge_with_fee_and_idempotent_replay(self):
        c1 = self.service.create_charge_v2(
            "tenant-a",
            10_000,
            "USD",
            fee_bps=250,
            idempotency_key="idem-001",
            metadata={"order": "ord-1"},
        )
        self.assertEqual(c1.fee_cents, 250)
        self.assertEqual(c1.net_cents, 9_750)

        c2 = self.service.create_charge_v2(
            "tenant-a",
            10_000,
            "USD",
            fee_bps=250,
            idempotency_key="idem-001",
            metadata={"order": "ord-1"},
        )
        self.assertEqual(c1.charge_id, c2.charge_id)
        self.assertEqual(len(self.repo.list_charges("tenant-a")), 1)
        self.assertEqual(len(self.repo.list_postings(c1.charge_id)), 3)

        v1_doc = serialize_charge_v1(c1)
        v2_doc = serialize_charge_v2(c1)
        self.assertEqual(v1_doc["amount"], "100.00")
        self.assertEqual(v2_doc["net_cents"], 9_750)


if __name__ == "__main__":
    unittest.main()
