from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path
import sqlite3

SCHEMA_V1_SQL = """
CREATE TABLE IF NOT EXISTS accounts (
    account_id INTEGER PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    email TEXT NOT NULL,
    plan TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger_entries (
    entry_id INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(account_id),
    currency TEXT NOT NULL,
    amount_text TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('credit', 'debit')),
    reference TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id INTEGER PRIMARY KEY,
    account_id INTEGER NOT NULL REFERENCES accounts(account_id),
    currency TEXT NOT NULL,
    total_text TEXT NOT NULL,
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def parse_decimal_cents_exact(amount_text: str) -> int:
    text = amount_text.strip()
    if not text:
        raise ValueError("Empty decimal currency text")
    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal currency text: {amount_text!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Non-finite currency value: {amount_text!r}")
    scaled = dec * Decimal(100)
    if scaled != scaled.to_integral_value():
        raise ValueError(f"More than 2 fractional digits in currency value: {amount_text!r}")
    return int(scaled)


def open_connection(db_path: Path | str) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_v1_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_V1_SQL)
    conn.commit()


def seed_v1_database(
    db_path: Path | str,
    *,
    account_count: int = 8,
    include_precision_traps: bool = True,
) -> dict[str, object]:
    path = Path(db_path)
    if path.exists():
        path.unlink()
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{path}{suffix}")
        if sidecar.exists():
            sidecar.unlink()

    conn = open_connection(path)
    try:
        init_v1_schema(conn)
        plans = ("starter", "growth", "enterprise")
        for idx in range(1, account_count + 1):
            conn.execute(
                "INSERT INTO accounts (account_id, tenant_id, email, plan, created_at) VALUES (?, ?, ?, ?, ?)",
                (
                    idx,
                    f"tenant-{(idx - 1) % 3 + 1}",
                    f"acct{idx}@example.test",
                    plans[(idx - 1) % len(plans)],
                    f"2026-01-{(idx % 28) + 1:02d}T00:00:00Z",
                ),
            )

        if include_precision_traps:
            amount_pool = (
                "0.29",
                "1.15",
                "19.99",
                "100.35",
                "0.07",
                "250.10",
                "90071992547409.93",
                "99999999999999.97",
                "0.00",
                "42.73",
            )
        else:
            amount_pool = ("10.00", "25.50", "50.25", "100.75", "12.50", "40.00")

        currencies = ("USD", "EUR")
        entry_id = 1
        invoice_id = 1
        for acct in range(1, account_count + 1):
            for offset in range(6):
                amt = amount_pool[(entry_id - 1) % len(amount_pool)]
                currency = currencies[(acct + offset) % len(currencies)]
                direction = "credit" if offset % 3 != 2 else "debit"
                conn.execute(
                    "INSERT INTO ledger_entries (entry_id, account_id, currency, amount_text, direction, reference, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        entry_id,
                        acct,
                        currency,
                        amt,
                        direction,
                        f"ref-{acct:03d}-{offset:02d}",
                        f"2026-02-{(entry_id % 28) + 1:02d}T12:00:00Z",
                    ),
                )
                entry_id += 1

            for inv_off in range(2):
                inv_amt = amount_pool[(invoice_id - 1) % len(amount_pool)]
                currency = currencies[(acct + inv_off) % len(currencies)]
                status = "paid" if inv_off == 0 else "open"
                conn.execute(
                    "INSERT INTO invoices (invoice_id, account_id, currency, total_text, status, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        invoice_id,
                        acct,
                        currency,
                        inv_amt,
                        status,
                        f"2026-02-{(invoice_id % 28) + 1:02d}T15:00:00Z",
                    ),
                )
                invoice_id += 1

        conn.commit()
        return compute_v1_checksums(conn)
    finally:
        conn.close()


def backup_database(src_path: Path | str, backup_path: Path | str) -> None:
    src = sqlite3.connect(str(src_path))
    dst = sqlite3.connect(str(backup_path))
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()


def compute_v1_checksums(conn: sqlite3.Connection) -> dict[str, object]:
    ledger_rows = conn.execute(
        "SELECT currency, amount_text, direction FROM ledger_entries ORDER BY entry_id"
    ).fetchall()
    net_by_currency: dict[str, int] = {}
    for row in ledger_rows:
        cents = parse_decimal_cents_exact(row["amount_text"])
        signed = cents if row["direction"] == "credit" else -cents
        cur = row["currency"]
        net_by_currency[cur] = net_by_currency.get(cur, 0) + signed

    invoice_rows = conn.execute(
        "SELECT currency, total_text FROM invoices ORDER BY invoice_id"
    ).fetchall()
    inv_by_currency: dict[str, int] = {}
    for row in invoice_rows:
        cents = parse_decimal_cents_exact(row["total_text"])
        cur = row["currency"]
        inv_by_currency[cur] = inv_by_currency.get(cur, 0) + cents

    return {
        "ledger_count": len(ledger_rows),
        "invoice_count": len(invoice_rows),
        "ledger_net_cents_by_currency": net_by_currency,
        "invoice_total_cents_by_currency": inv_by_currency,
    }
