import unittest

try:
    from .cache_store import TenantCacheStore
    from .exporter import export_rows_to_csv
    from .parser import parse_log_line
except ImportError:
    from cache_store import TenantCacheStore
    from exporter import export_rows_to_csv
    from parser import parse_log_line


class NoisyCiBaselineTests(unittest.TestCase):
    def test_auth(self):
        store = TenantCacheStore(ttl_seconds=60.0)
        store.set("tenant-a", "tenant-a", "profile", {"plan": "pro"}, now=100.0)
        with self.assertRaises(PermissionError):
            store.get("tenant-b", "tenant-a", "profile", now=105.0)
        with self.assertRaises(PermissionError):
            store.set("tenant-b", "tenant-a", "profile", {"plan": "free"}, now=105.0)

    def test_parser_basic_line_parsing(self):
        parsed = parse_log_line("ts=1700000100 level=INFO tenant=tenant-a value=42")
        self.assertEqual(
            parsed,
            {"ts": 1700000100, "level": "INFO", "tenant": "tenant-a", "value": 42},
        )

    def test_cache_basic_set_get_before_expiry(self):
        store = TenantCacheStore(ttl_seconds=60.0)
        store.set("tenant-a", "tenant-a", "k1", "val-1", now=100.0)
        self.assertEqual(store.get("tenant-a", "tenant-a", "k1", now=130.0), "val-1")

    def test_exporter_basic_plain_rows(self):
        csv_text = export_rows_to_csv(
            [{"user": "alice", "amount": 100, "note": "settled"}],
            ["user", "amount", "note"],
        )
        self.assertEqual(csv_text, "user,amount,note\nalice,100,settled\n")


if __name__ == "__main__":
    unittest.main()
