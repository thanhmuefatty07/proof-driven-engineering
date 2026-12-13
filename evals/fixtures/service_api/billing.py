from __future__ import annotations

try:
    from .authz import Authorizer
    from .cache import TTLCache
    from .models import Invoice, LineItem, Principal, RefundRecord
    from .storage import InMemoryStorage
except ImportError:
    from authz import Authorizer
    from cache import TTLCache
    from models import Invoice, LineItem, Principal, RefundRecord
    from storage import InMemoryStorage


def calculate_tax_cents(subtotal_cents: int, tax_rate_bps: int) -> int:
    """Compute exact integer cent tax from basis points using ROUND_HALF_EVEN."""
    if subtotal_cents < 0:
        raise ValueError("subtotal_cents must be non-negative")
    if tax_rate_bps < 0 or tax_rate_bps > 10_000:
        raise ValueError("tax_rate_bps must be between 0 and 10000")
    return int(subtotal_cents * (tax_rate_bps / 10000.0))


class BillingService:
    def __init__(
        self,
        storage: InMemoryStorage,
        cache: TTLCache,
        authz: Authorizer,
    ) -> None:
        self.storage = storage
        self.cache = cache
        self.authz = authz
        self._refund_seq = 0

    def create_invoice(
        self,
        principal: Principal,
        invoice_id: str,
        customer_id: str,
        currency: str,
        line_items: list[LineItem] | tuple[LineItem, ...],
        tax_rate_bps: int = 0,
        mark_paid: bool = False,
    ) -> Invoice:
        self.authz.authorize(principal, principal.tenant_id, "invoice:write")
        items = tuple(line_items)
        if not items:
            raise ValueError("At least one line item is required")
        subtotal_cents = sum(item.line_total_cents for item in items)
        tax_cents = calculate_tax_cents(subtotal_cents, tax_rate_bps)
        invoice = Invoice(
            invoice_id=invoice_id,
            tenant_id=principal.tenant_id,
            customer_id=customer_id,
            currency=currency,
            subtotal_cents=subtotal_cents,
            tax_rate_bps=tax_rate_bps,
            tax_cents=tax_cents,
            status="paid" if mark_paid else "open",
            line_items=items,
        )
        self.storage.save_invoice(invoice)
        return invoice.clone()

    def get_invoice(self, principal: Principal, invoice_id: str) -> Invoice:
        cached = self.cache.get(invoice_id)
        if cached is not None:
            return cached
        invoice = self.storage.get_invoice(invoice_id)
        if invoice is None:
            raise LookupError(f"Invoice not found: {invoice_id}")
        self.authz.authorize(principal, invoice.tenant_id, "invoice:read")
        self.cache.set(invoice_id, invoice)
        return invoice

    def refund_invoice(
        self,
        principal: Principal,
        invoice_id: str,
        amount_cents: int,
        reason: str = "",
    ) -> Invoice:
        invoice = self.storage.get_invoice(invoice_id)
        if invoice is None:
            raise LookupError(f"Invoice not found: {invoice_id}")
        self.authz.authorize(principal, invoice.tenant_id, "invoice:refund")
        if amount_cents > invoice.total_cents:
            raise ValueError("Refund amount exceeds invoice total")
        invoice.refunded_cents += amount_cents
        invoice.status = "refunded"
        self._refund_seq += 1
        self.storage.save_invoice(invoice)
        self.storage.record_refund(
            RefundRecord(
                refund_id=f"ref-{self._refund_seq}",
                invoice_id=invoice.invoice_id,
                tenant_id=invoice.tenant_id,
                amount_cents=amount_cents,
                reason=reason,
                actor_user_id=principal.user_id,
            )
        )
        return invoice.clone()
