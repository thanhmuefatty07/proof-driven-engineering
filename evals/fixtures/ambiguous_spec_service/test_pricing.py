from datetime import datetime, timezone
import unittest

try:
    from .coupons import Coupon
    from .pricing import OrderInput, OrderLine, price_order
    from .webhooks import V1LegacyConsumer, build_order_settled_webhook
except ImportError:
    from coupons import Coupon
    from pricing import OrderInput, OrderLine, price_order
    from webhooks import V1LegacyConsumer, build_order_settled_webhook


class PricingBaselineTests(unittest.TestCase):
    def test_basic_order_without_shipping_or_stacking(self):
        order = OrderInput(
            order_id="ord-100",
            lines=(OrderLine(sku="widget", unit_price_cents=10_000, quantity=2),),
            shipping_cents=0,
            created_at=datetime(2026, 6, 15, 5, 0, 0, tzinfo=timezone.utc),
            vat_rate_bps=1000,
        )
        priced = price_order(order)
        self.assertEqual(priced.gross_cents, 20_000)
        self.assertEqual(priced.discount_cents, 0)
        self.assertEqual(priced.taxable_cents, 20_000)
        self.assertEqual(priced.vat_cents, 2_000)
        self.assertEqual(priced.net_cents, 22_000)
        self.assertEqual(priced.settlement_date, "2026-06-15")

    def test_single_coupon_before_vat_zero_shipping(self):
        coupon = Coupon(code="VIP10", category="loyalty", percent_bps=1000)
        order = OrderInput(
            order_id="ord-101",
            lines=(OrderLine(sku="hoodie", unit_price_cents=5_000, quantity=2),),
            shipping_cents=0,
            created_at=datetime(2026, 6, 15, 4, 30, 0, tzinfo=timezone.utc),
            coupons=(coupon,),
            vat_rate_bps=1000,
        )
        priced = price_order(order)
        self.assertEqual(priced.gross_cents, 10_000)
        self.assertEqual(priced.discount_cents, 1_000)
        self.assertEqual(priced.taxable_cents, 9_000)
        self.assertEqual(priced.vat_cents, 900)
        self.assertEqual(priced.net_cents, 9_900)
        self.assertEqual(priced.applied_coupons, ("VIP10",))

    def test_legacy_v1_webhook_consumer_contract(self):
        order = OrderInput(
            order_id="ord-102",
            lines=(OrderLine(sku="mug", unit_price_cents=2_500, quantity=1),),
            shipping_cents=0,
            created_at=datetime(2026, 6, 15, 3, 0, 0, tzinfo=timezone.utc),
            vat_rate_bps=800,
        )
        priced = price_order(order)
        payload = build_order_settled_webhook(priced)
        parsed = V1LegacyConsumer.parse_v1_payload(payload)
        self.assertEqual(parsed["order_id"], "ord-102")
        self.assertEqual(parsed["gross_cents"], 2_500)
        self.assertEqual(parsed["settlement_date"], "2026-06-15")


if __name__ == "__main__":
    unittest.main()
