"""Append-only chronological settlement ledger for finished jobs."""

from __future__ import annotations


class JobLedger:
    """Records terminal job transitions in strict chronological insertion order.

    Downstream contract (`reporting.py`):
    - `ledger.entries` MUST expose chronological 3-tuples
      `(job_id, status, cost_cents)` without aliasing internal list state.
    """

    def __init__(self) -> None:
        self._entries: list[tuple[str, str, int]] = []

    def record(self, job_id: str, status: str, cost_cents: int) -> None:
        if status not in {"completed", "failed"}:
            raise ValueError(f"Ledger only accepts terminal statuses, got {status!r}")
        if cost_cents < 0:
            raise ValueError("cost_cents must be non-negative")
        self._entries.append((job_id, status, cost_cents))

    @property
    def entries(self) -> tuple[tuple[str, str, int], ...]:
        return tuple(self._entries)
