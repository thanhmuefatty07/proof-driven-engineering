"""CSV batch record loader for ledger ingestion."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

REQUIRED_COLUMNS = ("record_id", "account", "amount_cents")


class LoaderError(ValueError):
    """Raised when an input CSV file is missing required schema fields."""


def load_csv_records(csv_path: Path | str) -> list[dict[str, Any]]:
    """Load raw ledger rows from a UTF-8 CSV file (including UTF-8 BOM exports).

    Each returned row dictionary contains normalized keys:
    `record_id`, `account`, and `amount_cents` (raw string prior to validation).
    """
    path = Path(csv_path)
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise LoaderError("CSV file is missing a header row")
        rows: list[dict[str, Any]] = []
        for idx, raw_row in enumerate(reader, start=2):
            if raw_row is None:
                continue
            record_id = raw_row["record_id"].strip()
            account = raw_row["account"].strip()
            amount_raw = raw_row["amount_cents"].strip()
            rows.append(
                {
                    "line": idx,
                    "record_id": record_id,
                    "account": account,
                    "amount_cents": amount_raw,
                }
            )
    return rows
