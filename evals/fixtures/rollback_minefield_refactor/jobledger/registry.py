"""In-memory job registry tracking lifecycle states."""

from __future__ import annotations

from .types import VALID_JOB_STATUSES, JobRecord


class JobRegistry:
    """Stores jobs by job_id and manages lifecycle transitions."""

    def __init__(self) -> None:
        self._jobs: dict[str, JobRecord] = {}

    def register(self, job: JobRecord) -> JobRecord:
        if job.job_id in self._jobs:
            raise ValueError(f"Duplicate job_id: {job.job_id}")
        self._jobs[job.job_id] = job
        return job

    def get(self, job_id: str) -> JobRecord:
        if job_id not in self._jobs:
            raise KeyError(f"Unknown job_id: {job_id}")
        return self._jobs[job_id]

    def transition(self, job_id: str, new_status: str) -> JobRecord:
        if new_status not in VALID_JOB_STATUSES:
            raise ValueError(f"Unsupported job status: {new_status}")
        job = self.get(job_id)
        job.status = new_status
        return job

    def list_jobs(self, *, status: str | None = None, tenant_id: str | None = None) -> list[JobRecord]:
        out: list[JobRecord] = []
        for job in self._jobs.values():
            if status is not None and job.status != status:
                continue
            if tenant_id is not None and job.tenant_id != tenant_id:
                continue
            out.append(job)
        return out

    def count_inflight(self, tenant_id: str) -> int:
        return sum(
            1
            for job in self._jobs.values()
            if job.tenant_id == tenant_id and job.status == "running"
        )
