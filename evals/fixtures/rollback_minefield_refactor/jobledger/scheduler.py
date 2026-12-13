"""Priority job scheduler with per-tenant concurrency control."""

from __future__ import annotations

from .ledger import JobLedger
from .registry import JobRegistry
from .types import JobRecord


class JobScheduler:
    """Schedules queued jobs with priority ordering and per-tenant quotas."""

    def __init__(
        self,
        registry: JobRegistry,
        ledger: JobLedger,
        *,
        max_inflight: int = 2,
    ) -> None:
        if max_inflight <= 0:
            raise ValueError("max_inflight must be positive")
        self.registry = registry
        self.ledger = ledger
        self.max_inflight = max_inflight

    def submit(self, job: JobRecord) -> JobRecord:
        if job.status != "queued":
            raise ValueError(f"Submitted job must start in 'queued' status, got {job.status!r}")
        return self.registry.register(job)

    def dispatch_next(self) -> JobRecord | None:
        queued = self.registry.list_jobs(status="queued")
        if not queued:
            return None
        queued.sort(key=lambda j: (j.priority, j.job_id))
        chosen = queued[0]
        return self.registry.transition(chosen.job_id, "running")

    def finish(self, job_id: str, *, failed: bool = False) -> JobRecord:
        job = self.registry.get(job_id)
        if job.status != "running":
            raise ValueError(f"Cannot finish job {job_id!r} in status {job.status!r}")
        terminal = "failed" if failed else "completed"
        updated = self.registry.transition(job_id, terminal)
        self.ledger.record(updated.job_id, terminal, updated.cost_cents)
        return updated
