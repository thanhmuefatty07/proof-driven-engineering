"""Structured log parser and inclusive event window slicer."""

from __future__ import annotations

from typing import Sequence


def parse_log_line(line: str) -> dict[str, object]:
    """Parse a space-delimited key=value telemetry line."""
    tokens = line.strip().split()
    if not tokens:
        raise ValueError("Empty telemetry line")
    parsed: dict[str, str] = {}
    for tok in tokens:
        if "=" not in tok:
            raise ValueError(f"Malformed token without '=': {tok!r}")
        k, v = tok.split("=", 1)
        parsed[k] = v
    for required in ("ts", "level", "tenant", "value"):
        if required not in parsed:
            raise ValueError(f"Missing required field: {required}")
    return {
        "ts": int(parsed["ts"]),
        "level": parsed["level"],
        "tenant": parsed["tenant"],
        "value": int(parsed["value"]),
    }


def extract_inclusive_window(
    events: Sequence[dict[str, object]],
    start_index: int,
    end_index: int,
) -> list[dict[str, object]]:
    """Return events from start_index through end_index INCLUSIVE.

    Contract:
    - Raises ValueError if start_index < 0, end_index < start_index, or
      end_index >= len(events).
    - Returned slice includes both `events[start_index]` and `events[end_index]`.
    """
    if start_index < 0 or end_index < start_index or end_index >= len(events):
        raise ValueError(
            f"Invalid inclusive window [{start_index}, {end_index}] for {len(events)} events"
        )
    return list(events[start_index:end_index])
