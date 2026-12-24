from __future__ import annotations

import sqlite3

from .money import parse_amount_to_cents


def init_v1_schema(conn: sqlite3.Connection) -> None:
    """Initialize the legacy v1 charges table."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS charges (
            charge_id TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            amount_str TEXT NOT NULL,
            currency TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


def migrate_to_v2(conn: sqlite3.Connection) -> None:
    """Upgrade a v1 database to support v2 charge attributes, postings, and idempotency."""
    existing_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(charges)").fetchall()
    }
    if not existing_cols:
        init_v1_schema(conn)
        existing_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(charges)").fetchall()
        }

    additions = (
        ("amount_cents", "INTEGER"),
        ("fee_bps", "INTEGER DEFAULT 0"),
        ("fee_cents", "INTEGER DEFAULT 0"),
        ("net_cents", "INTEGER"),
        ("idempotency_key", "TEXT"),
        ("schema_version", "INTEGER DEFAULT 1"),
        ("metadata_json", "TEXT DEFAULT '{}'"),
    )
    for col, col_type in additions:
        if col not in existing_cols:
            conn.execute(f"ALTER TABLE charges ADD COLUMN {col} {col_type}")

    rows = conn.execute(
        "SELECT charge_id, amount_str FROM charges WHERE amount_cents IS NULL"
    ).fetchall()
    for charge_id, amount_str in rows:
        cents = parse_amount_to_cents(amount_str)
        conn.execute(
            "UPDATE charges SET amount_cents = ?, fee_bps = 0, fee_cents = 0, net_cents = ? WHERE charge_id = ?",
            (cents, cents, charge_id),
        )

    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ledger_postings (
            posting_id TEXT PRIMARY KEY,
            charge_id TEXT NOT NULL,
            tenant_id TEXT NOT NULL,
            account_kind TEXT NOT NULL,
            amount_cents INTEGER NOT NULL,
            currency TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS idempotency_records (
            idempotency_key TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            payload_hash TEXT NOT NULL,
            charge_id TEXT NOT NULL
        )
        """
    )
    conn.commit()
