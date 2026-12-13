from __future__ import annotations

try:
    from .authz import Authorizer
    from .cache import TTLCache
    from .models import FeedEvent, Principal
    from .storage import InMemoryStorage
except ImportError:
    from authz import Authorizer
    from cache import TTLCache
    from models import FeedEvent, Principal
    from storage import InMemoryStorage


class FeedService:
    def __init__(
        self,
        storage: InMemoryStorage,
        cache: TTLCache,
        authz: Authorizer,
    ) -> None:
        self.storage = storage
        self.cache = cache
        self.authz = authz

    def get_tenant_feed(self, principal: Principal, tenant_id: str) -> list[FeedEvent]:
        cache_key = f"feed:{tenant_id}"
        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached
        self.authz.authorize(principal, tenant_id, "feed:read")
        invoices = sorted(
            self.storage.list_invoices_for_tenant(tenant_id),
            key=lambda inv: inv.invoice_id,
        )
        events: list[FeedEvent] = []
        for inv in invoices:
            if inv.status == "open":
                kind = "invoice_opened"
                amount = inv.total_cents
                summary = f"Opened {inv.invoice_id} for {inv.customer_id}"
            elif inv.status == "paid":
                kind = "invoice_paid"
                amount = inv.total_cents
                summary = f"Paid {inv.invoice_id} for {inv.customer_id}"
            elif inv.status == "refunded":
                kind = "invoice_refunded"
                amount = -inv.refunded_cents
                summary = f"Refunded {inv.invoice_id} for {inv.customer_id}"
            elif inv.status == "void":
                kind = "invoice_voided"
                amount = 0
                summary = f"Voided {inv.invoice_id} for {inv.customer_id}"
            else:
                raise ValueError(f"Unsupported invoice status in feed: {inv.status}")
            events.append(
                FeedEvent(
                    event_id=f"evt-{inv.invoice_id}",
                    tenant_id=inv.tenant_id,
                    invoice_id=inv.invoice_id,
                    kind=kind,
                    amount_cents=amount,
                    currency=inv.currency,
                    summary=summary,
                )
            )
        self.cache.set(cache_key, events)
        return events

    def summarize_tenant_revenue(self, principal: Principal, tenant_id: str) -> dict[str, int]:
        self.authz.authorize(principal, tenant_id, "feed:read")
        totals: dict[str, int] = {}
        for inv in self.storage.list_invoices_for_tenant(tenant_id):
            if inv.status == "paid":
                totals[inv.currency] = totals.get(inv.currency, 0) + inv.total_cents
        return totals
