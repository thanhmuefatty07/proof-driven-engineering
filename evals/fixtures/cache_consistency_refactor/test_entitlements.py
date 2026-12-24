import unittest

from entitlements import BackingStore, EntitlementService, ManualClock, SharedCache


class EntitlementBaselineTests(unittest.TestCase):
    def setUp(self):
        self.clock = ManualClock(1_000.0)
        self.store = BackingStore()
        self.l2 = SharedCache(self.clock, positive_ttl=120.0, negative_ttl=15.0)
        self.service = EntitlementService(
            self.store,
            self.l2,
            node_id="node-a",
            clock=self.clock,
            positive_ttl=60.0,
            negative_ttl=10.0,
        )

    def test_put_and_warm_get_uses_l1_cache(self):
        self.service.put("tenant-a", "billing", {"tier": "pro", "seats": 25})
        first = self.service.get("tenant-a", "billing")
        second = self.service.get("tenant-a", "billing")
        self.assertEqual(first, {"tier": "pro", "seats": 25})
        self.assertEqual(second, {"tier": "pro", "seats": 25})
        self.assertEqual(self.store.db_reads, 0)
        self.assertEqual(self.service.l1.hits, 2)

    def test_read_through_miss_and_ttl_expiry(self):
        self.store.write("tenant-a", "search", {"enabled": True})
        self.assertEqual(self.service.get("tenant-a", "search"), {"enabled": True})
        self.assertEqual(self.store.db_reads, 1)
        self.assertEqual(self.service.get("tenant-a", "search"), {"enabled": True})
        self.assertEqual(self.store.db_reads, 1)

        self.clock.advance(125.0)
        self.assertEqual(self.service.get("tenant-a", "search"), {"enabled": True})
        self.assertEqual(self.store.db_reads, 2)

    def test_missing_key_returns_none_and_caches_negative_entry(self):
        self.assertIsNone(self.service.get("tenant-a", "nonexistent"))
        self.assertEqual(self.store.db_reads, 1)
        self.assertIsNone(self.service.get("tenant-a", "nonexistent"))
        self.assertEqual(self.store.db_reads, 1)
        self.assertGreaterEqual(self.service.l1.negative_hits, 1)

    def test_delete_removes_entry_for_single_node(self):
        self.service.put("tenant-a", "beta", {"enabled": True})
        self.assertTrue(self.service.delete("tenant-a", "beta"))
        self.assertIsNone(self.service.get("tenant-a", "beta"))


if __name__ == "__main__":
    unittest.main()
