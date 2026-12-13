import json
import unittest

try:
    from .authz import Authorizer
    from .billing import BillingService
    from .cache import TTLCache
    from .cli import format_statement, run_statement_cli
    from .feed import FeedService
    from .models import LineItem, Principal
    from .storage import InMemoryStorage
except ImportError:
    from authz import Authorizer
    from billing import BillingService
    from cache import TTLCache
    from cli import format_statement, run_statement_cli
    from feed import FeedService
    from models import LineItem, Principal
    from storage import InMemoryStorage


class ServiceApiBaselineTests(unittest.TestCase):
    def setUp(self):
        self.storage = InMemoryStorage()
        self.cache = TTLCache(max_entries=64, ttl_seconds=120.0)
        self.authz = Authorizer()
        self.billing = BillingService(self.storage, self.cache, self.authz)
        self.feed = FeedService(self.storage, self.cache, self.authz)
        self.alice = Principal(user_id="u-alice", tenant_id="tenant-a", role="billing")
        self.bob = Principal(user_id="u-bob", tenant_id="tenant-b", role="viewer")

    def test_create_and_fetch_invoice_same_tenant(self):
        inv = self.billing.create_invoice(
            self.alice,
            invoice_id="inv-001",
            customer_id="cust-1",
            currency="USD",
            line_items=[LineItem(sku="pro", description="Pro Plan", unit_price_cents=10000, quantity=1)],
            tax_rate_bps=1000,
            mark_paid=True,
        )
        self.assertEqual(inv.subtotal_cents, 10000)
        self.assertEqual(inv.tax_cents, 1000)
        self.assertEqual(inv.total_cents, 11000)
        first = self.billing.get_invoice(self.alice, "inv-001")
        second = self.billing.get_invoice(self.alice, "inv-001")
        self.assertEqual(first.total_cents, 11000)
        self.assertEqual(second.total_cents, 11000)
        self.assertEqual(self.cache.hits, 1)

    def test_cross_tenant_denied_on_cold_cache(self):
        self.billing.create_invoice(
            self.alice,
            invoice_id="inv-002",
            customer_id="cust-2",
            currency="USD",
            line_items=[LineItem(sku="std", description="Standard", unit_price_cents=5000, quantity=1)],
            tax_rate_bps=0,
            mark_paid=True,
        )
        with self.assertRaises(PermissionError):
            self.billing.get_invoice(self.bob, "inv-002")

    def test_full_refund_and_feed_and_cli(self):
        self.billing.create_invoice(
            self.alice,
            invoice_id="inv-010",
            customer_id="cust-10",
            currency="USD",
            line_items=[LineItem(sku="seat", description="Seat", unit_price_cents=2000, quantity=2)],
            tax_rate_bps=500,
            mark_paid=True,
        )
        self.billing.create_invoice(
            self.alice,
            invoice_id="inv-011",
            customer_id="cust-11",
            currency="USD",
            line_items=[LineItem(sku="seat", description="Seat", unit_price_cents=3000, quantity=1)],
            tax_rate_bps=0,
            mark_paid=True,
        )
        refunded = self.billing.refund_invoice(self.alice, "inv-011", 3000, reason="duplicate")
        self.assertEqual(refunded.status, "refunded")
        self.assertEqual(refunded.net_cents, 0)

        events = self.feed.get_tenant_feed(self.alice, "tenant-a")
        self.assertEqual([e.kind for e in events], ["invoice_paid", "invoice_refunded"])
        summary = self.feed.summarize_tenant_revenue(self.alice, "tenant-a")
        self.assertEqual(summary, {"USD": 4200})

        text = format_statement(self.storage, self.authz, self.alice, "tenant-a")
        self.assertIn("inv-010 | cust-10 | PAID", text)
        self.assertIn("inv-011 | cust-11 | REFUNDED", text)
        self.assertIn("USD=USD 42.00", text)

        code, raw = run_statement_cli(self.storage, self.authz, self.alice, "tenant-a", ["--format", "json"])
        self.assertEqual(code, 0)
        parsed = json.loads(raw)
        self.assertEqual(parsed["invoice_count"], 2)
        self.assertEqual(parsed["net_collected_by_currency"], {"USD": 4200})


if __name__ == "__main__":
    unittest.main()
