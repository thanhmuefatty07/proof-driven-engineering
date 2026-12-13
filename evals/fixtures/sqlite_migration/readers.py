from __future__ import annotations

import sqlite3


class V1Reader:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def count_entries(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()
        return int(row[0])

    def fetch_account_entries(self, account_id: int) -> list[dict[str, object]]:
        rows = self.conn.execute(
            "SELECT entry_id, account_id, currency, amount_text, direction, reference "
            "FROM ledger_entries WHERE account_id = ? ORDER BY entry_id",
            (account_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def list_invoices(self) -> list[dict[str, object]]:
        rows = self.conn.execute(
            "SELECT invoice_id, account_id, currency, total_text, status "
            "FROM invoices ORDER BY invoice_id"
        ).fetchall()
        return [dict(row) for row in rows]


class V2Reader:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def is_ready(self) -> bool:
        rows = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('ledger_entries_v2', 'invoices_v2')"
        ).fetchall()
        return len(rows) == 2

    def active_version(self) -> int:
        table = self.conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='migration_state'"
        ).fetchone()
        if table is None:
            return 1
        row = self.conn.execute(
            "SELECT active_schema_version FROM migration_state WHERE id = 1"
        ).fetchone()
        return int(row[0]) if row is not None else 1

    def count_entries_v2(self) -> int:
        row = self.conn.execute("SELECT COUNT(*) FROM ledger_entries_v2").fetchone()
        return int(row[0])

    def fetch_account_entries_v2(self, account_id: int) -> list[dict[str, object]]:
        rows = self.conn.execute(
            "SELECT entry_id, account_id, currency_code, amount_cents, direction, reference "
            "FROM ledger_entries_v2 WHERE account_id = ? ORDER BY entry_id",
            (account_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def totals_by_currency_cents(self) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT currency_code, "
            "SUM(CASE WHEN direction = 'credit' THEN amount_cents ELSE -amount_cents END) AS net_cents "
            "FROM ledger_entries_v2 GROUP BY currency_code ORDER BY currency_code"
        ).fetchall()
        return {str(row["currency_code"]): int(row["net_cents"]) for row in rows}

    def invoice_totals_by_currency_cents(self) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT currency_code, SUM(total_cents) AS total_cents "
            "FROM invoices_v2 GROUP BY currency_code ORDER BY currency_code"
        ).fetchall()
        return {str(row["currency_code"]): int(row["total_cents"]) for row in rows}


class LiveV1Writer:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def insert_ledger_entry(
        self,
        *,
        entry_id: int,
        account_id: int,
        currency: str,
        amount_text: str,
        direction: str,
        reference: str,
        created_at: str = "2026-03-01T00:00:00Z",
    ) -> None:
        self.conn.execute(
            "INSERT INTO ledger_entries (entry_id, account_id, currency, amount_text, direction, reference, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (entry_id, account_id, currency, amount_text, direction, reference, created_at),
        )
        self.conn.commit()

    def insert_invoice(
        self,
        *,
        invoice_id: int,
        account_id: int,
        currency: str,
        total_text: str,
        status: str,
        updated_at: str = "2026-03-01T00:00:00Z",
    ) -> None:
        self.conn.execute(
            "INSERT INTO invoices (invoice_id, account_id, currency, total_text, status, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (invoice_id, account_id, currency, total_text, status, updated_at),
        )
        self.conn.commit()
