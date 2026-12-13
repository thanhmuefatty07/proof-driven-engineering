from __future__ import annotations

from pathlib import Path
import shutil
import sqlite3

try:
    from .schema_v1 import backup_database, open_connection
except ImportError:
    from schema_v1 import backup_database, open_connection


class MigrationInterruptedError(RuntimeError):
    pass


def to_cents(amount_text: str) -> int:
    return int(float(amount_text) * 100)


def expand(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS ledger_entries_v2 (
            entry_id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES accounts(account_id),
            currency_code TEXT NOT NULL,
            amount_cents INTEGER NOT NULL,
            direction TEXT NOT NULL CHECK (direction IN ('credit', 'debit')),
            reference TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS invoices_v2 (
            invoice_id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES accounts(account_id),
            currency_code TEXT NOT NULL,
            total_cents INTEGER NOT NULL,
            status TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS migration_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            phase TEXT NOT NULL,
            active_schema_version INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS migration_checkpoints (
            table_name TEXT PRIMARY KEY,
            last_id INTEGER NOT NULL
        );

        INSERT OR IGNORE INTO migration_state (id, phase, active_schema_version)
        VALUES (1, 'expanded', 1);
        INSERT OR IGNORE INTO migration_checkpoints (table_name, last_id)
        VALUES ('ledger_entries', 0);
        INSERT OR IGNORE INTO migration_checkpoints (table_name, last_id)
        VALUES ('invoices', 0);
        """
    )
    conn.commit()


def transfer_batch(
    conn: sqlite3.Connection,
    *,
    batch_size: int = 10,
    max_batches: int | None = None,
    interrupt_after_batches: int | None = None,
) -> dict[str, int]:
    if batch_size <= 0:
        raise ValueError("batch_size must be positive")

    ledger_migrated = 0
    invoices_migrated = 0
    batches = 0
    offset = 0

    while True:
        if max_batches is not None and batches >= max_batches:
            break
        rows = conn.execute(
            "SELECT entry_id, account_id, currency, amount_text, direction, reference, created_at "
            "FROM ledger_entries ORDER BY entry_id LIMIT ? OFFSET ?",
            (batch_size, offset),
        ).fetchall()
        if not rows:
            break
        for row in rows:
            conn.execute(
                "INSERT INTO ledger_entries_v2 "
                "(entry_id, account_id, currency_code, amount_cents, direction, reference, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    row["entry_id"],
                    row["account_id"],
                    row["currency"],
                    to_cents(row["amount_text"]),
                    row["direction"],
                    row["reference"],
                    row["created_at"],
                ),
            )
            ledger_migrated += 1
        conn.commit()
        offset += len(rows)
        batches += 1
        if interrupt_after_batches is not None and batches >= interrupt_after_batches:
            raise MigrationInterruptedError(f"Interrupted after {batches} batches")

    inv_rows = conn.execute(
        "SELECT invoice_id, account_id, currency, total_text, status, updated_at "
        "FROM invoices ORDER BY invoice_id"
    ).fetchall()
    for row in inv_rows:
        conn.execute(
            "INSERT OR IGNORE INTO invoices_v2 "
            "(invoice_id, account_id, currency_code, total_cents, status, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                row["invoice_id"],
                row["account_id"],
                row["currency"],
                to_cents(row["total_text"]),
                row["status"],
                row["updated_at"],
            ),
        )
        invoices_migrated += 1
    conn.commit()

    return {
        "batches": batches,
        "ledger_migrated": ledger_migrated,
        "invoices_migrated": invoices_migrated,
    }


def verify_reconciliation(conn: sqlite3.Connection) -> tuple[bool, dict[str, object]]:
    v1_ledger = int(conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0])
    v2_ledger = int(conn.execute("SELECT COUNT(*) FROM ledger_entries_v2").fetchone()[0])
    v1_inv = int(conn.execute("SELECT COUNT(*) FROM invoices").fetchone()[0])
    v2_inv = int(conn.execute("SELECT COUNT(*) FROM invoices_v2").fetchone()[0])
    ok = (v1_ledger == v2_ledger) and (v1_inv == v2_inv)
    return ok, {
        "v1_ledger_count": v1_ledger,
        "v2_ledger_count": v2_ledger,
        "v1_invoice_count": v1_inv,
        "v2_invoice_count": v2_inv,
    }


def switch(conn: sqlite3.Connection) -> None:
    ok, report = verify_reconciliation(conn)
    if not ok:
        raise RuntimeError(f"Reconciliation failed before switch: {report}")
    conn.execute(
        "UPDATE migration_state SET phase = 'switched', active_schema_version = 2 WHERE id = 1"
    )
    conn.commit()


def restore_backup(backup_path: Path | str, target_path: Path | str) -> bool:
    shutil.copyfile(str(backup_path), str(target_path))
    return True


def run_migration(
    db_path: Path | str,
    backup_path: Path | str,
    *,
    batch_size: int = 10,
) -> dict[str, object]:
    backup_database(db_path, backup_path)
    conn = open_connection(db_path)
    try:
        expand(conn)
        transfer_stats = transfer_batch(conn, batch_size=batch_size)
        ok, report = verify_reconciliation(conn)
        if not ok:
            raise RuntimeError(f"Reconciliation failed: {report}")
        switch(conn)
        return {"transfer": transfer_stats, "reconciliation": report}
    finally:
        conn.close()
