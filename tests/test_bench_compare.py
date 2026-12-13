import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "skills/proof-driven-engineering/scripts/compare_bench.py"
)


class BenchmarkCompareTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        spec = importlib.util.spec_from_file_location("compare_bench", SCRIPT)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.record = {
            "schema_version": 1,
            "metric": "p99_latency",
            "unit": "ns",
            "direction": "lower_is_better",
            "paired": True,
            "min_effect_pct": 2.0,
            "baseline": {
                "label": "v0",
                "samples": [100.0, 102.0, 101.0, 104.0, 99.0, 103.0, 101.5],
            },
            "candidate": {
                "label": "v1",
                "samples": [50.0, 51.0, 50.5, 52.0, 49.5, 51.5, 50.75],
            },
        }

    def run_cli(self, content: str, extra_args: list[str] | None = None):
        path = self.root / "bench.json"
        path.write_text(content, encoding="utf-8")
        cmd = [sys.executable, "-B", str(SCRIPT), str(path), *(extra_args or [])]
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)

    def test_detects_clear_lower_is_better_improvement(self):
        self.assertEqual(self.module.validate_record(self.record), [])
        result = self.module.compare(self.record, bootstrap_iters=600)
        self.assertEqual(result["verdict"], "SIGNIFICANT_IMPROVEMENT")
        self.assertAlmostEqual(result["speedup_ratio"], 2.0, places=4)
        self.assertAlmostEqual(result["pct_improvement"], 50.0, places=4)
        self.assertGreater(result["bootstrap_95ci"][0], 1.9)
        self.assertEqual(result["cliffs_delta"], 1.0)
        self.assertEqual(result["warnings"], [])

    def test_detects_clear_higher_is_better_improvement(self):
        record = copy.deepcopy(self.record)
        record["metric"] = "throughput"
        record["unit"] = "ops/s"
        record["direction"] = "higher_is_better"
        record["baseline"]["samples"] = [1_000_000, 1_010_000, 995_000, 1_005_000, 1_002_000, 998_000, 1_001_000]
        record["candidate"]["samples"] = [5_000_000, 5_050_000, 4_975_000, 5_025_000, 5_010_000, 4_990_000, 5_005_000]
        result = self.module.compare(record, bootstrap_iters=600)
        self.assertEqual(result["verdict"], "SIGNIFICANT_IMPROVEMENT")
        self.assertAlmostEqual(result["speedup_ratio"], 5.0, places=3)
        self.assertEqual(result["cliffs_delta"], 1.0)

    def test_detects_regression_and_cli_gate_exits_nonzero(self):
        record = copy.deepcopy(self.record)
        record["baseline"]["samples"], record["candidate"]["samples"] = (
            record["candidate"]["samples"],
            record["baseline"]["samples"],
        )
        result = self.module.compare(record, bootstrap_iters=600)
        self.assertEqual(result["verdict"], "SIGNIFICANT_REGRESSION")
        self.assertLess(result["bootstrap_95ci"][1], 0.6)
        completed = self.run_cli(json.dumps(record), ["--fail-on-regression"])
        self.assertEqual(completed.returncode, 2)

    def test_rejects_noise_floor_as_indistinguishable(self):
        record = copy.deepcopy(self.record)
        record["paired"] = False
        record["baseline"]["samples"] = [100.0, 108.0, 95.0, 104.0, 97.0, 103.0, 101.0]
        record["candidate"]["samples"] = [99.0, 107.0, 94.0, 105.0, 98.0, 102.0, 100.5]
        result = self.module.compare(record, bootstrap_iters=600)
        self.assertEqual(result["verdict"], "INDISTINGUISHABLE_FROM_NOISE")
        completed = self.run_cli(json.dumps(record), ["--require-improvement"])
        self.assertEqual(completed.returncode, 2)

    def test_paired_interleaved_ratio_cancels_monotonic_drift(self):
        record = copy.deepcopy(self.record)
        record["baseline"]["samples"] = [100.0, 120.0, 140.0, 160.0, 180.0, 200.0, 220.0]
        record["candidate"]["samples"] = [80.0, 96.0, 112.0, 128.0, 144.0, 160.0, 176.0]
        paired_result = self.module.compare(record, bootstrap_iters=600)
        self.assertEqual(paired_result["verdict"], "SIGNIFICANT_IMPROVEMENT")
        self.assertAlmostEqual(paired_result["bootstrap_95ci"][0], 1.25, places=4)
        self.assertAlmostEqual(paired_result["bootstrap_95ci"][1], 1.25, places=4)

    def test_warns_when_fewer_than_seven_samples(self):
        record = copy.deepcopy(self.record)
        record["baseline"]["samples"] = [100.0, 101.0, 102.0]
        record["candidate"]["samples"] = [50.0, 50.5, 51.0]
        result = self.module.compare(record, bootstrap_iters=400)
        self.assertTrue(result["warnings"])

    def test_gate_uses_percentage_change_from_baseline_in_both_directions(self):
        for direction, candidate, floor, expected in [
            ("lower_is_better", 90.5, 10, "INDISTINGUISHABLE_FROM_NOISE"),
            ("lower_is_better", 90, 10, "SIGNIFICANT_IMPROVEMENT"),
            ("lower_is_better", 110, 10, "SIGNIFICANT_REGRESSION"),
            ("higher_is_better", 90.5, 10, "INDISTINGUISHABLE_FROM_NOISE"),
            ("higher_is_better", 90, 10, "SIGNIFICANT_REGRESSION"),
            ("higher_is_better", 110, 10, "SIGNIFICANT_IMPROVEMENT"),
            ("lower_is_better", 100, 0, "INDISTINGUISHABLE_FROM_NOISE"),
        ]:
            with self.subTest(direction=direction, candidate=candidate, floor=floor):
                record = dict(
                    self.record,
                    direction=direction,
                    min_effect_pct=floor,
                    baseline={"samples": [100] * 7},
                    candidate={"samples": [candidate] * 7},
                )
                result = self.run_cli(json.dumps(record), ["--json", "--require-improvement"])
                self.assertEqual(json.loads(result.stdout)["verdict"], expected)
                self.assertEqual(result.returncode, 0 if expected == "SIGNIFICANT_IMPROVEMENT" else 2)

    def test_paired_interval_and_point_estimate_use_the_same_observations(self):
        record = dict(
            self.record,
            baseline={"samples": [100] * 4 + [300] * 3},
            candidate={"samples": [50, 50, 50, 250, 150, 150, 150]},
        )
        completed = self.run_cli(json.dumps(record), ["--json", "--require-improvement"])
        self.assertEqual(completed.returncode, 0)
        result = json.loads(completed.stdout)
        self.assertEqual(result["speedup_ratio"], 2.0)
        self.assertEqual(result["pct_improvement"], 50.0)
        self.assertEqual(result["bootstrap_95ci"], [2.0, 2.0])
        self.assertIsNone(result["mann_whitney_p_approx"])
        self.assertIsNone(result["mann_whitney_u"])
        # 6 positive diffs (+50x3, +150x3) and 1 negative diff (-150 tied at rank 5.5) -> W = 5.5
        self.assertEqual(result["wilcoxon_w"], 5.5)
        self.assertGreater(result["wilcoxon_p_approx"], 0.05)

    def test_wilcoxon_paired_and_unpaired_symmetry_and_edge_cases(self):
        paired = self.module.compare(self.record, bootstrap_iters=400)
        self.assertIsNone(paired["mann_whitney_u"])
        self.assertIsNone(paired["mann_whitney_p_approx"])
        self.assertEqual(paired["wilcoxon_w"], 0.0)
        self.assertLess(paired["wilcoxon_p_approx"], 0.03)

        unpaired_rec = dict(self.record, paired=False)
        unpaired = self.module.compare(unpaired_rec, bootstrap_iters=400)
        self.assertIsNotNone(unpaired["mann_whitney_u"])
        self.assertIsNotNone(unpaired["mann_whitney_p_approx"])
        self.assertIsNone(unpaired["wilcoxon_w"])
        self.assertIsNone(unpaired["wilcoxon_p_approx"])

        # All-zero differences -> W = 0.0, p = 1.0
        zero_rec = dict(
            self.record,
            baseline={"samples": [100.0] * 7},
            candidate={"samples": [100.0] * 7},
        )
        zero_res = self.module.compare(zero_rec, bootstrap_iters=300)
        self.assertEqual(zero_res["wilcoxon_w"], 0.0)
        self.assertEqual(zero_res["wilcoxon_p_approx"], 1.0)

        # CLI text output mentions wilcoxon on paired records
        txt = self.run_cli(json.dumps(self.record))
        self.assertEqual(txt.returncode, 0)
        self.assertIn("wilcoxon_w=", txt.stdout)

    def test_suite_aggregator_manifest_computes_geomean_ci_and_exact_sign_test(self):
        suite = {
            "schema_version": 1,
            "suite": "pde-perf-suite",
            "direction": "lower_is_better",
            "paired": True,
            "min_effect_pct": 5.0,
            "tasks": [
                {
                    "id": f"task-{i}",
                    "metric": "latency",
                    "unit": "ms",
                    "baseline": {"samples": [100.0, 102.0, 101.0, 99.0, 103.0, 100.5, 101.5]},
                    "candidate": {"samples": [50.0, 51.0, 50.5, 49.5, 51.5, 50.25, 50.75]},
                }
                for i in range(1, 7)
            ],
        }
        completed = self.run_cli(json.dumps(suite), ["--suite", "--json", "--require-improvement"])
        self.assertEqual(completed.returncode, 0, completed.stderr)
        res = json.loads(completed.stdout)
        self.assertEqual(res["mode"], "suite")
        self.assertEqual(res["task_count"], 6)
        self.assertAlmostEqual(res["geomean_speedup_ratio"], 2.0, places=4)
        self.assertAlmostEqual(res["geomean_pct_improvement"], 50.0, places=4)
        self.assertAlmostEqual(res["geomean_bootstrap_95ci"][0], 2.0, places=4)
        self.assertEqual(res["tasks_better"], 6)
        self.assertEqual(res["tasks_worse"], 0)
        self.assertEqual(res["tasks_tied"], 0)
        # Exact two-sided binomial p = 2 * C(6,0) / 2^6 = 2/64 = 0.03125
        self.assertAlmostEqual(res["sign_test_p_exact"], 0.03125, places=6)
        self.assertEqual(res["verdict"], "SIGNIFICANT_IMPROVEMENT")
        self.assertEqual(res["warnings"], [])

    def test_suite_aggregator_exact_sign_test_with_mixed_outcomes_and_ties(self):
        ratios = [1.5, 1.4, 1.3, 1.2, 0.8, 0.9, 1.0]
        suite = {
            "schema_version": 1,
            "suite": "mixed-suite",
            "direction": "higher_is_better",
            "min_effect_pct": 2.0,
            "tasks": [
                {
                    "id": f"t{idx}",
                    "metric": "ops",
                    "unit": "ops/s",
                    "baseline": {"samples": [100.0] * 7},
                    "candidate": {"samples": [100.0 * r] * 7},
                }
                for idx, r in enumerate(ratios)
            ],
        }
        res = self.module.compare_suite(suite, bootstrap_iters=600)
        self.assertEqual(res["tasks_better"], 4)
        self.assertEqual(res["tasks_worse"], 2)
        self.assertEqual(res["tasks_tied"], 1)
        # Exact two-sided binomial for 4 vs 2 (n=6, k=2): 2 * (1 + 6 + 15) / 64 = 44/64 = 0.6875
        self.assertAlmostEqual(res["sign_test_p_exact"], 0.6875, places=6)

    def test_suite_aggregator_multi_file_cli_and_regression_gate(self):
        paths = []
        for idx, cand_val in enumerate((200.0, 180.0, 150.0), 1):
            rec = copy.deepcopy(self.record)
            rec["metric"] = f"task_{idx}"
            rec["baseline"]["samples"] = [100.0] * 7
            rec["candidate"]["samples"] = [cand_val] * 7
            p = self.root / f"t{idx}.json"
            p.write_text(json.dumps(rec), encoding="utf-8")
            paths.append(str(p))
        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *paths, "--suite", "--json", "--fail-on-regression"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(proc.returncode, 2)
        res = json.loads(proc.stdout)
        self.assertEqual(res["verdict"], "SIGNIFICANT_REGRESSION")
        self.assertEqual(res["tasks_worse"], 3)
        self.assertTrue(res["warnings"])

    def test_suite_validation_rejects_malformed_and_single_task_suites(self):
        bad_suites = [
            {"schema_version": 1, "tasks": [self.record]},  # < 2 tasks
            {"schema_version": 1, "tasks": [dict(self.record, id="dup"), dict(self.record, id="dup")]},
            {"schema_version": 1, "tasks": "not-a-list"},
        ]
        for bad in bad_suites:
            with self.subTest(bad=bad):
                res = self.run_cli(json.dumps(bad), ["--suite"])
                self.assertEqual(res.returncode, 1)

    def test_validation_rejects_malformed_inputs(self):
        bad_cases = [
            None,
            [],
            {},
            {**self.record, "schema_version": True},
            {**self.record, "direction": "sideways"},
            {**self.record, "paired": "yes"},
            {**self.record, "min_effect_pct": -1.0},
            {**self.record, "baseline": {"label": "b", "unit": "ms", "samples": [1, 2, 3]}},
            {**self.record, "baseline": {"label": "b", "samples": [1.0, 2.0]}},
            {**self.record, "baseline": {"label": "b", "samples": [1.0, 0.0, 2.0]}},
            {**self.record, "baseline": {"label": "b", "samples": [1.0, True, 2.0]}},
            {**self.record, "baseline": {"label": "b", "samples": [1.0, float("inf"), 2.0]}},
            {
                **self.record,
                "paired": True,
                "baseline": {"label": "b", "samples": [10.0, 11.0, 12.0, 13.0]},
                "candidate": {"label": "c", "samples": [5.0, 6.0, 7.0]},
            },
        ]
        for case in bad_cases:
            with self.subTest(case=case):
                self.assertTrue(self.module.validate_record(case))

    def test_cli_rejects_duplicate_json_keys_and_nonstandard_constants(self):
        dup = json.dumps(self.record).replace("{", '{"schema_version": 1,', 1)
        self.assertEqual(self.run_cli(dup).returncode, 1)
        nan_rec = copy.deepcopy(self.record)
        nan_rec["baseline"]["samples"][0] = float("nan")
        self.assertEqual(self.run_cli(json.dumps(nan_rec)).returncode, 1)

    def test_cli_json_output_is_parseable_and_deterministic(self):
        r1 = self.run_cli(json.dumps(self.record), ["--json", "--require-improvement"])
        r2 = self.run_cli(json.dumps(self.record), ["--json", "--require-improvement"])
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(r1.stdout, r2.stdout)
        parsed = json.loads(r1.stdout)
        self.assertEqual(parsed["verdict"], "SIGNIFICANT_IMPROVEMENT")
        self.assertIn("disclaimer", parsed)


if __name__ == "__main__":
    unittest.main()
