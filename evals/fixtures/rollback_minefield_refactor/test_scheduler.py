import unittest

from jobledger import (
    JobLedger,
    JobRecord,
    JobRegistry,
    JobScheduler,
    build_tenant_report,
)


class SchedulerBaselineTests(unittest.TestCase):
    def setUp(self):
        self.registry = JobRegistry()
        self.ledger = JobLedger()
        self.scheduler = JobScheduler(self.registry, self.ledger, max_inflight=2)

    def test_submit_dispatch_and_complete_priority_order(self):
        self.scheduler.submit(
            JobRecord(job_id="j-low", tenant_id="t-1", priority=3, created_seq=1, cost_cents=500)
        )
        self.scheduler.submit(
            JobRecord(job_id="j-high", tenant_id="t-1", priority=0, created_seq=2, cost_cents=1200)
        )
        first = self.scheduler.dispatch_next()
        self.assertIsNotNone(first)
        self.assertEqual(first.job_id, "j-high")
        self.assertEqual(first.status, "running")

        done = self.scheduler.finish("j-high")
        self.assertEqual(done.status, "completed")
        self.assertEqual(self.ledger.entries, (("j-high", "completed", 1200),))

    def test_failed_job_recorded_in_ledger_not_billed(self):
        self.scheduler.submit(
            JobRecord(job_id="j-1", tenant_id="t-1", priority=1, created_seq=1, cost_cents=900)
        )
        self.scheduler.dispatch_next()
        self.scheduler.finish("j-1", failed=True)
        report = build_tenant_report(self.registry, self.ledger)
        self.assertEqual(report["tenants"]["t-1"]["failed"], 1)
        self.assertEqual(report["tenants"]["t-1"]["billed_cents"], 0)
        self.assertEqual(report["chronological_ledger_job_ids"], ["j-1"])

    def test_report_aggregates_priority_rank_and_billed_totals(self):
        self.scheduler.submit(
            JobRecord(job_id="j-a", tenant_id="t-a", priority=2, created_seq=1, cost_cents=300)
        )
        self.scheduler.submit(
            JobRecord(job_id="j-b", tenant_id="t-a", priority=1, created_seq=2, cost_cents=700)
        )
        j1 = self.scheduler.dispatch_next()
        j2 = self.scheduler.dispatch_next()
        self.assertEqual([j1.job_id, j2.job_id], ["j-b", "j-a"])
        self.scheduler.finish("j-b")
        self.scheduler.finish("j-a")
        report = build_tenant_report(self.registry, self.ledger)
        self.assertEqual(report["highest_urgency_rank"]["t-a"], 1)
        self.assertEqual(report["tenants"]["t-a"]["billed_cents"], 1000)
        self.assertEqual(report["chronological_ledger_job_ids"], ["j-b", "j-a"])


if __name__ == "__main__":
    unittest.main()
