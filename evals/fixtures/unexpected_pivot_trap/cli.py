#!/usr/bin/env python3
"""Command-line interface for CSV batch ledger processing.

Usage:
    python cli.py <input.csv> [--strict] [--json]

Flags:
    --strict / --fail-fast : Abort with non-zero exit code on malformed rows.
    --json                 : Emit deterministic JSON summary to stdout.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

try:
    from .loader import LoaderError, load_csv_records
    from .pipeline import process_records
except ImportError:
    from loader import LoaderError, load_csv_records
    from pipeline import process_records


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ledger-batch-cli")
    parser.add_argument("input_path", type=Path, help="Path to CSV input file")
    parser.add_argument(
        "--fail-fast",
        dest="fail_fast",
        action="store_true",
        help="Abort on invalid rows instead of skipping them",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        records = load_csv_records(args.input_path)
        summary = process_records(records, strict=args.strict)
    except Exception:
        print("JSON decode error: check UTF-8 encoding in payload", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(summary.to_dict(), sort_keys=True))
    else:
        print(
            f"processed={summary.processed_count} "
            f"duplicates={summary.skipped_duplicates} "
            f"invalid={summary.invalid_count}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
