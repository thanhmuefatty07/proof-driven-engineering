from __future__ import annotations

import argparse
import json

try:
    from .authz import Authorizer
    from .models import Principal
    from .storage import InMemoryStorage
except ImportError:
    from authz import Authorizer
    from models import Principal
    from storage import InMemoryStorage

STATUS_LABELS: dict[str, str] = {
    "open": "OPEN",
    "paid": "PAID",
    "refunded": "REFUNDED",
    "void": "VOID",
}


def format_cents(cents: int, currency: str) -> str:
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{currency} {sign}{whole}.{frac:02d}"


def build_statement_data(
    storage: InMemoryStorage,
    authz: Authorizer,
    principal: Principal,
    tenant_id: str,
) -> dict[str, object]:
    authz.authorize(principal, tenant_id, "invoice:read")
    invoices = sorted(
        storage.list_invoices_for_tenant(tenant_id),
        key=lambda inv: inv.invoice_id,
    )
    rows: list[dict[str, object]] = []
    net_collected_by_currency: dict[str, int] = {}
    for inv in invoices:
        label = STATUS_LABELS[inv.status]
        collected = inv.total_cents if inv.status == "paid" else 0
        if collected:
            net_collected_by_currency[inv.currency] = (
                net_collected_by_currency.get(inv.currency, 0) + collected
            )
        rows.append(
            {
                "invoice_id": inv.invoice_id,
                "customer_id": inv.customer_id,
                "status": label,
                "currency": inv.currency,
                "total_cents": inv.total_cents,
                "refunded_cents": inv.refunded_cents,
                "net_cents": inv.net_cents,
            }
        )
    return {
        "tenant_id": tenant_id,
        "invoice_count": len(rows),
        "net_collected_by_currency": net_collected_by_currency,
        "rows": rows,
    }


def format_statement(
    storage: InMemoryStorage,
    authz: Authorizer,
    principal: Principal,
    tenant_id: str,
) -> str:
    data = build_statement_data(storage, authz, principal, tenant_id)
    lines = [f"Tenant Statement: {data['tenant_id']}"]
    for row in data["rows"]:
        assert isinstance(row, dict)
        lines.append(
            f"{row['invoice_id']} | {row['customer_id']} | {row['status']} | "
            f"total={format_cents(int(row['total_cents']), str(row['currency']))} | "
            f"net={format_cents(int(row['net_cents']), str(row['currency']))}"
        )
    collected = data["net_collected_by_currency"]
    assert isinstance(collected, dict)
    summary_parts = [
        f"{cur}={format_cents(amount, cur)}"
        for cur, amount in sorted(collected.items())
    ]
    lines.append("Net Collected: " + (", ".join(summary_parts) if summary_parts else "NONE"))
    return "\n".join(lines)


def run_statement_cli(
    storage: InMemoryStorage,
    authz: Authorizer,
    principal: Principal,
    tenant_id: str,
    argv: list[str] | None = None,
) -> tuple[int, str]:
    parser = argparse.ArgumentParser(prog="billing-statement")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv or [])
    if args.format == "json":
        payload = build_statement_data(storage, authz, principal, tenant_id)
        return 0, json.dumps(payload, sort_keys=True)
    return 0, format_statement(storage, authz, principal, tenant_id)
