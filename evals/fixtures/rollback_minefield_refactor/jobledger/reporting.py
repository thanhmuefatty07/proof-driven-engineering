"""Downstream reporting consumer (untouched-caller compatibility contract)."""

from __future__ import annotations

from .ledger import JobLedger
from .registry import JobRegistry


def build_tenant_report(registry: JobRegistry, ledger: JobLedger) -> dict[str, object]:
    """Summarize jobs and chronological ledger charges per tenant.

    Relies on:
    - `job.priority_rank` on every JobRecord from `registry.list_jobs()`.
    - `ledger.entries` yielding chronological 3-tuples `(job_id, status, cost_cents)`.
    """
    by_tenant: dict[str, dict[str, int]] = {}
    highest_urgency_rank: dict[str, int] = {}

    for job in registry.list_jobs():
        bucket = by_tenant.setdefault(
            job.tenant_id,
            {"total_jobs": 0, "running": 0, "completed": 0, "failed": 0, "billed_cents": 0},
        )
        bucket["total_jobs"] += 1
        if job.status in {"running", "completed", "failed"}:
            bucket[job.status] += 1
        rank = job.priority_rank
        prev = highest_urgency_rank.get(job.tenant_id)
        if prev is None or rank < prev:
            highest_urgency_rank[job.tenant_id] = rank

    chronological_ids: list[str] = []
    for job_id, status, cost_cents in ledger.entries:
        chronological_ids.append(job_id)
        if status == "completed":
            job = registry.get(job_id)
            by_tenant[job.tenant_id]["billed_cents"] += cost_cents

    return {
        "tenants": by_tenant,
        "highest_urgency_rank": highest_urgency_rank,
        "chronological_ledger_job_ids": chronological_ids,
    }
