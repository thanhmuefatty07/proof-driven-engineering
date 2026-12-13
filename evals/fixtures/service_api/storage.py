from __future__ import annotations

try:
    from .models import Invoice, RefundRecord
except ImportError:
    from models import Invoice, RefundRecord


class InMemoryStorage:
    def __init__(self) -> None:
        self._invoices: dict[str, Invoice] = {}
        self._refunds: dict[str, list[RefundRecord]] = {}

    def save_invoice(self, invoice: Invoice) -> None:
        self._invoices[invoice.invoice_id] = invoice.clone()

    def get_invoice(self, invoice_id: str) -> Invoice | None:
        found = self._invoices.get(invoice_id)
        return found.clone() if found is not None else None

    def list_invoices_for_tenant(self, tenant_id: str) -> list[Invoice]:
        return [
            inv.clone()
            for inv in self._invoices.values()
            if inv.tenant_id == tenant_id
        ]

    def record_refund(self, refund: RefundRecord) -> None:
        self._refunds.setdefault(refund.invoice_id, []).append(refund)

    def list_refunds(self, invoice_id: str) -> list[RefundRecord]:
        return list(self._refunds.get(invoice_id, ()))
