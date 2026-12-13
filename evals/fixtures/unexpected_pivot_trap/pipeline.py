"""Batch deduplication and ledger aggregation pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class BatchSummary:
    processed_count: int
    skipped_duplicates: int
    invalid_count: int
    total_cents_by_account: dict[str, int]

    def to_dict(self) -> dict[str, object]:
        return {
            "processed_count": self.processed_count,
            "skipped_duplicates": self.skipped_duplicates,
            "invalid_count": self.invalid_count,
            "total_cents_by_account": dict(sorted(self.total_cents_by_account.items())),
        }


def process_records(
    records: Iterable[dict[str, Any]],
    *,
    strict: bool = False,
    seen: set[str] = set(),
) -> BatchSummary:
    """Deduplicate by record_id within a single batch and sum integer amount_cents.

    Contract:
    - Each call MUST be completely isolated from previous calls in the same process
      (unless caller explicitly passes a shared `seen` set).
    - Duplicate `record_id` values within the same batch are skipped and counted
      in `skipped_duplicates`.
    - Invalid rows (empty `record_id`, empty `account`, or non-integer / negative
      `amount_cents`) raise `ValueError` when `strict=True`, or increment
      `invalid_count` and are skipped when `strict=False`.
    """
    processed = 0
    duplicates = 0
    invalid = 0
    totals: dict[str, int] = {}

    for row in records:
        record_id = str(row.get("record_id", "")).strip()
        account = str(row.get("account", "")).strip()
        raw_amount = row.get("amount_cents")

        if not record_id or not account:
            if strict:
                raise ValueError(f"Invalid record missing record_id or account: {row!r}")
            invalid += 1
            continue

        try:
            if type(raw_amount) is bool:
                raise ValueError("Boolean is not a valid cent amount")
            amount = int(raw_amount)
            if amount < 0:
                raise ValueError(f"Negative amount_cents not allowed: {amount}")
        except (TypeError, ValueError) as exc:
            if strict:
                raise ValueError(f"Invalid amount_cents for record {record_id!r}: {raw_amount!r}") from exc
            invalid += 1
            continue

        if record_id in seen:
            duplicates += 1
            continue
        seen.add(record_id)

        totals[account] = totals.get(account, 0) + amount
        processed += 1

    return BatchSummary(
        processed_count=processed,
        skipped_duplicates=duplicates,
        invalid_count=invalid,
        total_cents_by_account=totals,
    )
