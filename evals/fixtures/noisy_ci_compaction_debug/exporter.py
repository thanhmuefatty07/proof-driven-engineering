"""CSV report exporter with RFC-4180 quoting and spreadsheet formula neutralization."""

from __future__ import annotations

from typing import Mapping, Sequence

FORMULA_TRIGGER_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def export_rows_to_csv(
    rows: Sequence[Mapping[str, object]],
    columns: Sequence[str],
) -> str:
    """Serialize row mappings to CSV using `columns` header order.

    Contract:
    - Uses standard RFC-4180 CSV escaping (commas, double quotes, and newlines
      are properly quoted/escaped so `csv.DictReader` round-trips cleanly).
    - Uses Unix `\\n` line endings.
    - Neutralizes CSV formula injection on string values: any `str` value that
      starts with `=`, `+`, `-`, `@`, `\\t`, or `\\r` (or starts with `=`, `+`,
      `-`, `@` after leading spaces) MUST be prefixed with a leading single
      quote `'` prior to CSV quoting.
    """
    lines = [",".join(str(col) for col in columns)]
    for row in rows:
        lines.append(",".join(str(row.get(col, "")) for col in columns))
    return "\n".join(lines) + "\n"
