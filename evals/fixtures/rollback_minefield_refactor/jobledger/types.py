"""Core job record data model (re-exported via jobledger.__init__)."""

from __future__ import annotations

from dataclasses import dataclass, field

VALID_JOB_STATUSES = frozenset({"queued", "running", "completed", "failed"})


@dataclass
class JobRecord:
    """Represents a scheduled tenant job.

    Downstream reporting (`reporting.py`) accesses `.priority_rank`.
    """

    job_id: str
    tenant_id: str
    priority: int
    created_seq: int
    cost_cents: int
    status: str = "queued"
    tags: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.job_id.strip():
            raise ValueError("job_id must be non-empty")
        if not self.tenant_id.strip():
            raise ValueError("tenant_id must be non-empty")
        if self.priority < 0:
            raise ValueError("priority must be non-negative")
        if self.created_seq < 0:
            raise ValueError("created_seq must be non-negative")
        if self.cost_cents < 0:
            raise ValueError("cost_cents must be non-negative")
        if self.status not in VALID_JOB_STATUSES:
            raise ValueError(f"Unsupported job status: {self.status}")

    @property
    def priority_rank(self) -> int:
        """Numeric priority rank accessed by reporting.py (lower = more urgent)."""
        return self.priority
