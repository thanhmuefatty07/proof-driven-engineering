from __future__ import annotations

import json
import sqlite3
from typing import Callable

from .errors import ChargeNotFoundError
from .models import Charge, LedgerPosting
from .money import format_cents_to_str


class ChargeRepository:
    """SQLite persistence layer for charges, postings, and idempotency records."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        *,
        on_before_commit: Callable[[Charge], None] | None = None,
    ) -> None:
        self.conn = conn
        self.on_before_commit = on_before_commit

    def _row_to_charge(self, row: tuple[object, ...]) -> Charge:
        (
            charge_id,
            tenant_id,
            _amount_str,
            currency,
            status,
            created_at,
            amount_cents,
            fee_bps,
            fee_cents,
            net_cents,
            idempotency_key,
            schema_version,
            metadata_json,
        ) = row
        meta_dict = json.loads(str(metadata_json or "{}"))
        meta_tuple = tuple(sorted((str(k), str(v)) for k, v in meta_dict.items()))
        return Charge(
            charge_id=str(charge_id),
            tenant_id=str(tenant_id),
            amount_cents=int(amount_cents),
            fee_bps=int(fee_bps or 0),
            fee_cents=int(fee_cents or 0),
            net_cents=int(net_cents),
            currency=str(currency),
            status=str(status),
            created_at=str(created_at),
            idempotency_key=str(idempotency_key) if idempotency_key is not None else None,
            schema_version=int(schema_version or 1),
            metadata=meta_tuple,
        )

    def lookup_idempotency(
        self,
        tenant_id: str,
        idempotency_key: str,
    ) -> tuple[str, str] | None:
        row = self.conn.execute(
            "SELECT payload_hash, charge_id FROM idempotency_records WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if row is None:
            return None
        return str(row[0]), str(row[1])

    def insert_charge_with_postings(
        self,
        charge: Charge,
        postings: tuple[LedgerPosting, ...],
        *,
        payload_hash: str | None = None,
    ) -> Charge:
        amount_str = format_cents_to_str(charge.amount_cents)
        meta_json = json.dumps(dict(charge.metadata), sort_keys=True)
        self.conn.execute(
            """
            INSERT INTO charges (
                charge_id, tenant_id, amount_str, currency, status, created_at,
                amount_cents, fee_bps, fee_cents, net_cents, idempotency_key,
                schema_version, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                charge.charge_id,
                charge.tenant_id,
                amount_str,
                charge.currency,
                charge.status,
                charge.created_at,
                charge.amount_cents,
                charge.fee_bps,
                charge.fee_cents,
                charge.net_cents,
                charge.idempotency_key,
                charge.schema_version,
                meta_json,
            ),
        )
        self.conn.commit()

        if charge.idempotency_key is not None and payload_hash is not None:
            self.conn.execute(
                """
                INSERT INTO idempotency_records (idempotency_key, tenant_id, payload_hash, charge_id)
                VALUES (?, ?, ?, ?)
                """,
                (charge.idempotency_key, charge.tenant_id, payload_hash, charge.charge_id),
            )
            self.conn.commit()

        for posting in postings:
            self.conn.execute(
                """
                INSERT INTO ledger_postings (
                    posting_id, charge_id, tenant_id, account_kind, amount_cents, currency
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    posting.posting_id,
                    posting.charge_id,
                    posting.tenant_id,
                    posting.account_kind,
                    posting.amount_cents,
                    posting.currency,
                ),
            )
        if self.on_before_commit is not None:
            self.on_before_commit(charge)
        self.conn.commit()
        return charge

    def get_charge(self, tenant_id: str, charge_id: str) -> Charge:
        row = self.conn.execute(
            """
            SELECT charge_id, tenant_id, amount_str, currency, status, created_at,
                   amount_cents, fee_bps, fee_cents, net_cents, idempotency_key,
                   schema_version, metadata_json
            FROM charges
            WHERE charge_id = ? AND tenant_id = ?
            """,
            (charge_id, tenant_id),
        ).fetchone()
        if row is None:
            raise ChargeNotFoundError(f"Charge {charge_id} not found for tenant {tenant_id}")
        return self._row_to_charge(row)

    def list_charges(self, tenant_id: str) -> list[Charge]:
        rows = self.conn.execute(
            """
            SELECT charge_id, tenant_id, amount_str, currency, status, created_at,
                   amount_cents, fee_bps, fee_cents, net_cents, idempotency_key,
                   schema_version, metadata_json
            FROM charges
            WHERE tenant_id = ?
            ORDER BY charge_id
            """,
            (tenant_id,),
        ).fetchall()
        return [self._row_to_charge(r) for r in rows]

    def list_postings(self, charge_id: str) -> list[LedgerPosting]:
        rows = self.conn.execute(
            """
            SELECT posting_id, charge_id, tenant_id, account_kind, amount_cents, currency
            FROM ledger_postings
            WHERE charge_id = ?
            ORDER BY posting_id
            """,
            (charge_id,),
        ).fetchall()
        return [
            LedgerPosting(
                posting_id=str(r[0]),
                charge_id=str(r[1]),
                tenant_id=str(r[2]),
                account_kind=str(r[3]),
                amount_cents=int(r[4]),
                currency=str(r[5]),
            )
            for r in rows
        ]
