import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
TELEMETRY_SCRIPT = REPO_ROOT / "benchmarks" / "telemetry.py"
COMPARE_BENCH_SCRIPT = (
    REPO_ROOT / "skills" / "proof-driven-engineering" / "scripts" / "compare_bench.py"
)


def _write_jsonl(path: Path, entries: list[object]) -> Path:
    lines = [
        e if isinstance(e, str) else json.dumps(e)
        for e in entries
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path


class TelemetryExtractorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        spec = importlib.util.spec_from_file_location("pde_telemetry", TELEMETRY_SCRIPT)
        assert spec is not None and spec.loader is not None
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)

    def test_extracts_all_metrics_dual_pricing_and_privacy(self):
        secret_user_path = "/Users/supersecret_alice/private_repo/skills/pde-diagnose/SKILL.md"
        secret_ref_path = "/Users/supersecret_alice/private_repo/skills/pde-diagnose/references/check.md"
        secret_alt_skill = "/Users/supersecret_alice/_skills_/custom/doc.md"
        secret_prompt_text = "CONFIDENTIAL_TOKEN_XYZ_999"

        transcript = _write_jsonl(
            self.root / "t1.jsonl",
            [
                {
                    "type": "USER_INPUT",
                    "step_index": 0,
                    "created_at": "2026-12-13T10:00:00Z",
                    "content": secret_prompt_text,
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "step_index": 1,
                    "created_at": "2026-12-13T10:00:05Z",
                    "model": "gemini-3.5-pro",
                    "input_tokens": 1000,
                    "cache_read_tokens": 2000,
                    "output_tokens": 250,
                    "content": "Checking skills.",  # 16 chars
                    "thinking": "Need to load skill first." * 4,  # 100 chars
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": secret_user_path}},
                        {"name": "read_file", "args": {"Path": secret_ref_path}},
                    ],
                },
                {
                    "type": "GENERIC",
                    "step_index": 2,
                    "created_at": "2026-12-13T10:00:07Z",
                    "status": "DONE",
                    "content": "a" * 4001,  # oversized > 4000
                },
                {
                    "type": "GENERIC",
                    "step_index": 3,
                    "created_at": "2026-12-13T10:00:08Z",
                    "status": "DONE",
                    "content": "b" * 4000,  # exactly 4000 -> NOT oversized
                },
                {
                    "type": "CHECKPOINT",
                    "step_index": 4,
                    "created_at": "2026-12-13T10:00:15Z",
                },
                {
                    "type": "PLANNER_RESPONSE",
                    "step_index": 5,
                    "created_at": "2026-12-13T10:00:20Z",
                    "model": "gemini-3.5-pro",
                    "input_tokens": 500,
                    "cache_read_tokens": 3000,
                    "output_tokens": 150,
                    "content": "Done!",  # 5 chars -> total visible 21
                    "thinking": "Verify." * 10,  # 70 chars -> total thinking 170
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": secret_alt_skill}},
                        {"name": "read_file", "args": {"Path": "/Users/supersecret_alice/tests/test_skill_suite.py"}},
                    ],
                },
                {
                    "type": "GENERIC",
                    "step_index": 6,
                    "created_at": "2026-12-13T10:00:25Z",
                    "status": "DONE",
                    "content": "truncated snippet",
                    "truncated_fields": ["content"],  # counts as oversized_tool_outputs_gt4k
                },
                {
                    "type": "GENERIC",
                    "step_index": 7,
                    "created_at": "2026-12-13T10:00:30Z",
                    "status": "DONE",
                    # Mentions SKILL.md inside regular code file -> must NOT count as skill load!
                    "content": 'assert "SKILL.md" in path',
                },
            ],
        )

        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["llm_turns"], 2)
        self.assertEqual(m["tool_calls"], 4)
        self.assertEqual(m["tools_per_turn"], 2.0)
        self.assertEqual(m["checkpoint_events"], 1)

        self.assertEqual(m["uncached_input_tokens"], 1500)
        self.assertEqual(m["cache_read_tokens"], 5000)
        self.assertEqual(m["total_input_tokens"], 6500)
        self.assertEqual(m["output_tokens"], 400)

        # Dual pricing verification:
        # std = 1500 + 0.10*5000 + 4.0*400 = 1500 + 500 + 1600 = 3600.0
        # alt = 1500 + 0.25*5000 + 5.0*400 = 1500 + 1250 + 2000 = 4750.0
        self.assertEqual(m["cost_units_std"], 3600.0)
        self.assertEqual(m["cost_units_alt"], 4750.0)

        self.assertEqual(m["visible_chatter_chars"], 21)
        self.assertEqual(m["hidden_thinking_chars"], 170)
        self.assertAlmostEqual(m["visible_to_thinking_ratio"], round(21 / 170, 4), places=4)

        self.assertEqual(m["skill_load_turns"], 2)
        self.assertEqual(m["skill_load_calls"], 3)

        self.assertEqual(m["oversized_tool_outputs_gt4k"], 2)
        self.assertEqual(m["tool_output_chars_total"], 4001 + 4000 + len("truncated snippet") + len('assert "SKILL.md" in path'))
        self.assertEqual(m["transcript_wall_sec"], 30.0)
        self.assertEqual(m["malformed_lines"], 0)
        self.assertEqual(m["models"], ["gemini-3.5-pro"])

        # Strict privacy: zero raw paths, usernames, or private transcript content!
        serialized = json.dumps(m)
        for forbidden in ("supersecret_alice", "private_repo", "SKILL.md", secret_prompt_text, str(self.root)):
            self.assertNotIn(forbidden, serialized)

    def test_retry_loops_and_rollbacks_detection(self):
        transcript = _write_jsonl(
            self.root / "friction.jsonl",
            [
                # Turn 1: failing pytest, followed by immediate blind retry -> retry_loop_events = 1
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-13T10:00:00Z",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "python -m unittest"}},
                        {"name": "run_command", "args": {"CommandLine": "python -m unittest"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nFAILED"},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nFAILED"},
                # Turn 2: identical failing read_file twice -> retry_loop_events = 2
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-13T10:00:05Z",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": "missing.py"}},
                        {"name": "read_file", "args": {"Path": "missing.py"}},
                    ],
                },
                {"type": "GENERIC", "status": "ERROR", "error": "file does not exist", "content": "err"},
                {"type": "GENERIC", "status": "ERROR", "error": "file does not exist", "content": "err"},
                # Turn 3: edit app.py -> test fail (NOT a retry loop because edit intervened!)
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-13T10:00:10Z",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "edit_file", "args": {"Path": "/repo/app.py"}},
                        {"name": "run_command", "args": {"CommandLine": "python -m unittest"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nstill failing"},
                # Turn 4: 2nd and 3rd rewrite of app.py after test failure -> triggers 1 rewrite rollback!
                {
                    "type": "PLANNER_RESPONSE",
                    "created_at": "2026-12-13T10:00:15Z",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "edit_file", "args": {"Path": "/repo/app.py"}},
                        {"name": "write_file", "args": {"Path": "/repo/app.py"}},
                        {"name": "run_command", "args": {"CommandLine": "git -C /repo checkout -- app.py"}},
                        {"name": "run_command", "args": {"CommandLine": "git restore other.py"}},
                        {"name": "run_command", "args": {"CommandLine": "git reset --hard HEAD"}},
                        {"name": "run_command", "args": {"CommandLine": "git revert --no-edit abc123"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0."},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0."},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0."},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0."},
            ],
        )

        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["retry_loop_events"], 2)
        # 1 from >=3 rewrites of app.py after test failure + 4 explicit git rollback commands = 5
        self.assertEqual(m["rollback_events"], 5)

    def test_editing_skill_md_does_not_count_as_skill_load(self):
        transcript = _write_jsonl(
            self.root / "edit_skill.jsonl",
            [
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 200,
                    "cache_read_tokens": 0,
                    "output_tokens": 50,
                    "tool_calls": [
                        {"name": "edit_file", "args": {"Path": "skills/pde-implement/SKILL.md"}},
                        {"name": "write_file", "args": {"Path": "skills/pde-implement/references/new.md"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "edited"},
                {"type": "GENERIC", "status": "DONE", "content": "written"},
            ],
        )
        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["skill_load_calls"], 0)
        self.assertEqual(m["skill_load_turns"], 0)

    def test_malformed_lines_resilience_and_zero_thinking(self):
        transcript = _write_jsonl(
            self.root / "malformed.jsonl",
            [
                "",
                "{not valid json",
                "12345",
                "[]",
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 400,
                    "cache_read_tokens": 100,
                    "output_tokens": 50,
                    "content": "Visible only",
                    "model": "/bad/path/model",  # sanitized out
                },
                {
                    "type": "GENERIC",
                    "tool": "run_command",
                    "command": "pytest",
                    "exit_code": 1,
                    "content": "fail 1",
                },
                {
                    "type": "GENERIC",
                    "tool": "run_command",
                    "command": "pytest",
                    "exit_code": 1,
                    "content": "fail 2",
                },
            ],
        )
        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["malformed_lines"], 3)
        self.assertEqual(m["llm_turns"], 1)
        self.assertEqual(m["tool_calls"], 2)
        self.assertEqual(m["retry_loop_events"], 1)
        self.assertIsNone(m["visible_to_thinking_ratio"])
        self.assertIsNone(m["transcript_wall_sec"])
        self.assertEqual(m["models"], [])

    def test_cli_single_and_batch_emits_valid_compare_bench_files(self):
        # Create 2 tasks x 3 paired runs x 2 arms (baseline vs pde_v2) = 12 transcripts
        manifest_entries = []
        for task_idx, task in enumerate(("ambiguous_spec_service", "unexpected_pivot_trap")):
            for run_idx in range(3):
                for arm, in_tok, out_tok, dur in (
                    ("baseline", 4000 + run_idx * 200 + task_idx * 100, 900 + run_idx * 50, 45),
                    ("pde_v2", 1800 + run_idx * 100 + task_idx * 50, 400 + run_idx * 20, 20),
                ):
                    tfile = self.root / f"{arm}_{task}_{run_idx}.jsonl"
                    _write_jsonl(
                        tfile,
                        [
                            {
                                "type": "PLANNER_RESPONSE",
                                "created_at": "2026-12-13T10:00:00Z",
                                "input_tokens": in_tok,
                                "cache_read_tokens": 2000,
                                "output_tokens": out_tok,
                                "content": "step",
                                "thinking": "reason",
                                "tool_calls": [{"name": "read_file", "args": {"Path": "a.py"}}],
                            },
                            {
                                "type": "GENERIC",
                                "created_at": f"2026-12-13T10:00:{dur:02d}Z",
                                "status": "DONE",
                                "content": "ok",
                            },
                        ],
                    )
                    manifest_entries.append(
                        {
                            "arm": arm,
                            "task": task,
                            "pair_id": f"p{run_idx}",
                            "transcript_path": tfile.name,
                        }
                    )

        # Single CLI test
        single_proc = subprocess.run(
            [sys.executable, "-B", str(TELEMETRY_SCRIPT), str(self.root / "baseline_ambiguous_spec_service_0.jsonl"), "--json"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(single_proc.returncode, 0, single_proc.stderr)
        single_data = json.loads(single_proc.stdout)
        self.assertEqual(single_data["llm_turns"], 1)
        self.assertEqual(single_data["cost_units_std"], 4000 + 200 + 3600)

        # Batch CLI + compare_bench export test
        manifest_path = self.root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest_entries), encoding="utf-8")
        compare_dir = self.root / "compare_out"

        batch_proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(TELEMETRY_SCRIPT),
                "--batch",
                str(manifest_path),
                "--emit-compare-dir",
                str(compare_dir),
                "--baseline-arm",
                "baseline",
                "--json",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(batch_proc.returncode, 0, batch_proc.stderr)
        batch_data = json.loads(batch_proc.stdout)
        self.assertEqual(batch_data["run_count"], 12)
        self.assertEqual(batch_data["arms"], ["baseline", "pde_v2"])
        self.assertNotIn(str(self.root), batch_proc.stdout)
        self.assertNotIn("transcript_path", batch_proc.stdout)

        # Verify compare_bench.py accepts emitted single AND suite files cleanly!
        std_file = compare_dir / "baseline_vs_pde_v2__cost_units_std.json"
        alt_file = compare_dir / "baseline_vs_pde_v2__cost_units_alt.json"
        suite_file = compare_dir / "baseline_vs_pde_v2_cost_units_std__suite.json"
        self.assertTrue(std_file.is_file())
        self.assertTrue(alt_file.is_file())
        self.assertTrue(suite_file.is_file())

        cmp_single = subprocess.run(
            [sys.executable, "-B", str(COMPARE_BENCH_SCRIPT), str(std_file), "--json", "--require-improvement"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(cmp_single.returncode, 0, cmp_single.stderr + cmp_single.stdout)
        cmp_res = json.loads(cmp_single.stdout)
        self.assertEqual(cmp_res["verdict"], "SIGNIFICANT_IMPROVEMENT")
        self.assertTrue(cmp_res["paired"])

        cmp_suite = subprocess.run(
            [sys.executable, "-B", str(COMPARE_BENCH_SCRIPT), str(suite_file), "--suite", "--json"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(cmp_suite.returncode, 0, cmp_suite.stderr + cmp_suite.stdout)
        suite_res = json.loads(cmp_suite.stdout)
        self.assertEqual(suite_res["mode"], "suite")
        self.assertEqual(suite_res["task_count"], 2)

    def test_retry_and_rollback_anti_false_positive_boundaries(self):
        transcript = _write_jsonl(
            self.root / "boundaries.jsonl",
            [
                # Consecutive failing distinct commands without read/edit -> retry_loop_events = 1
                # Then read_file + repeat exact failing cmd1 -> retry_loop_events = 2
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": True,  # bool must be ignored (0)
                    "cache_read_tokens": -50,  # negative must be ignored (0)
                    "output_tokens": 10,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "pytest test_a.py"}},
                        {"name": "run_command", "args": {"CommandLine": "pytest test_b.py"}},
                        {"name": "read_file", "args": {"Path": "a.py"}},
                        {"name": "run_command", "args": {"CommandLine": "pytest test_a.py"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1."},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 2."},
                {"type": "GENERIC", "status": "DONE", "content": "source code"},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1."},
                # 3 edits across 3 DIFFERENT files + 2 edits on same file then passing test -> 0 rollbacks
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 10,
                    "tool_calls": [
                        {"name": "edit_file", "args": {"Path": "a.py"}},
                        {"name": "edit_file", "args": {"Path": "b.py"}},
                        {"name": "edit_file", "args": {"Path": "c.py"}},
                        {"name": "edit_file", "args": {"Path": "a.py"}},
                        {"name": "run_command", "args": {"CommandLine": "pytest test_a.py"}},
                        # New failure then 2 more edits of a.py -> still < 3 in this episode -> 0 rollbacks!
                        {"name": "run_command", "args": {"CommandLine": "pytest test_b.py"}},
                        {"name": "edit_file", "args": {"Path": "a.py"}},
                        {"name": "edit_file", "args": {"Path": "a.py"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0."},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1."},
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
            ],
        )
        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["uncached_input_tokens"], 100)
        self.assertEqual(m["cache_read_tokens"], 0)
        self.assertEqual(m["retry_loop_events"], 2)
        self.assertEqual(m["rollback_events"], 0)

    def test_batch_pair_id_alignment_skips_unmatched_runs(self):
        entries = []
        # Baseline has p0, p1, p2, p3; candidate misses p1 -> must pair p0, p2, p3 cleanly without shifting p1->p2!
        for arm, vals in (
            ("baseline", [("p0", 1000), ("p1", 9999), ("p2", 2000), ("p3", 3000)]),
            ("pde_v2", [("p3", 1500), ("p0", 500), ("p2", 1000)]),
        ):
            for pid, in_tok in vals:
                tf = self.root / f"{arm}_{pid}.jsonl"
                _write_jsonl(
                    tf,
                    [
                        {
                            "type": "PLANNER_RESPONSE",
                            "input_tokens": in_tok,
                            "cache_read_tokens": 0,
                            "output_tokens": 100,
                        }
                    ],
                )
                entries.append(
                    {
                        "arm": arm,
                        "task": "t_align",
                        "pair_id": pid,
                        "transcript_path": tf.name,
                    }
                )
        mpath = self.root / "align_manifest.json"
        mpath.write_text(json.dumps(entries), encoding="utf-8")
        report = self.mod.process_batch_manifest(mpath, baseline_arm="baseline")
        by_metric = {r["metric"]: r for r in report["compare_bench_records"]}
        rec = by_metric["uncached_input_tokens"]
        self.assertEqual(rec["baseline"]["samples"], [1000.0, 2000.0, 3000.0])
        self.assertEqual(rec["candidate"]["samples"], [500.0, 1000.0, 1500.0])
        self.assertEqual(rec["metadata"]["pairs"], ["t_align#p0", "t_align#p2", "t_align#p3"])

    def test_antigravity_json_stringified_and_truncated_args(self):
        # Exact real Antigravity transcript encoding where string args are JSON-encoded
        # (and long args end with <truncated N bytes> without a closing quote).
        transcript = _write_jsonl(
            self.root / "agy_encoded.jsonl",
            [
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 500,
                    "cache_read_tokens": 1000,
                    "output_tokens": 100,
                    "tool_calls": [
                        {
                            "name": "read_file",
                            "args": {"Path": json.dumps(r"C:\repo\skills\pde-diagnose\SKILL.md")},
                        },
                        {
                            "name": "run_command",
                            "args": {"CommandLine": json.dumps("cd /repo\npytest -q")},
                        },
                        {
                            "name": "edit_file",
                            "args": {"Path": json.dumps(r"C:\repo\app.py")},
                        },
                        {
                            "name": "edit_file",
                            "args": {"Path": json.dumps(r"C:\repo\app.py")},
                        },
                        {
                            "name": "write_file",
                            "args": {"Path": json.dumps(r"C:\repo\app.py")},
                        },
                        {
                            "name": "run_command",
                            "args": {"CommandLine": json.dumps("git checkout -- app.py")},
                        },
                        {
                            "name": "run_command",
                            "args": {"CommandLine": json.dumps("Set-Location C:\\repo\ngit restore foo.py")},
                        },
                        {
                            "name": "run_command",
                            "args": {
                                "CommandLine": '"Set-Location C:\\\\repo\\ngit reset --hard HEAD\n<truncated 128 bytes>'
                            },
                        },
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "skill text"},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nFAILED"},
                {"type": "GENERIC", "status": "DONE", "content": "edited 1"},
                {"type": "GENERIC", "status": "DONE", "content": "edited 2"},
                {"type": "GENERIC", "status": "DONE", "content": "written 3"},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0."},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0."},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0."},
            ],
        )
        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["skill_load_calls"], 1)
        self.assertEqual(m["skill_load_turns"], 1)
        # 1 from >=3 post-failure rewrites of c:/repo/app.py + 3 git rollback commands (plain, multiline, truncated)
        self.assertEqual(m["rollback_events"], 4)
        self.assertEqual(m["retry_loop_events"], 0)

    def test_read_file_and_zero_exit_stdout_exit_code_text_not_misclassified(self):
        transcript = _write_jsonl(
            self.root / "log_reads.jsonl",
            [
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 300,
                    "cache_read_tokens": 0,
                    "output_tokens": 50,
                    "tool_calls": [
                        {"name": "read_file", "args": {"Path": json.dumps("ci_failure_log.txt")}},
                        {"name": "read_file", "args": {"Path": json.dumps("ci_failure_log.txt")}},
                        {"name": "edit_file", "args": {"Path": json.dumps("parser.py")}},
                        {"name": "edit_file", "args": {"Path": json.dumps("parser.py")}},
                        {"name": "edit_file", "args": {"Path": json.dumps("parser.py")}},
                        {"name": "run_command", "args": {"CommandLine": json.dumps("grep exit ci_failure_log.txt")}},
                        {"name": "run_command", "args": {"CommandLine": json.dumps("grep returncode ci_failure_log.txt")}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "log line: step failed with exit code 1"},
                {"type": "GENERIC", "status": "DONE", "content": "log line: worker returncode: 2"},
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Created At: 2026-12-13T10:00:00Z\nCommand exited with code 0.\n\nCommand output:\nexit code 1\n",
                },
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Created At: 2026-12-13T10:00:01Z\nCommand exited with code 0.\n\nCommand output:\nreturncode: 2\n",
                },
            ],
        )
        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["retry_loop_events"], 0)
        self.assertEqual(m["rollback_events"], 0)

    def test_batch_rejects_duplicate_and_partial_pair_ids(self):
        tf = _write_jsonl(
            self.root / "single.jsonl",
            [{"type": "PLANNER_RESPONSE", "input_tokens": 100, "cache_read_tokens": 0, "output_tokens": 20}],
        )

        dup_manifest = self.root / "dup_manifest.json"
        dup_manifest.write_text(
            json.dumps(
                [
                    {"arm": "baseline", "task": "t1", "pair_id": "p0", "transcript_path": tf.name},
                    {"arm": "baseline", "task": "t1", "pair_id": "p0", "transcript_path": tf.name},
                    {"arm": "pde_v2", "task": "t1", "pair_id": "p0", "transcript_path": tf.name},
                    {"arm": "pde_v2", "task": "t1", "pair_id": "p1", "transcript_path": tf.name},
                ]
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "Duplicate pair_id"):
            self.mod.process_batch_manifest(dup_manifest, baseline_arm="baseline")

        partial_manifest = self.root / "partial_manifest.json"
        partial_manifest.write_text(
            json.dumps(
                [
                    {"arm": "baseline", "task": "t1", "pair_id": "p0", "transcript_path": tf.name},
                    {"arm": "baseline", "task": "t1", "transcript_path": tf.name},
                    {"arm": "pde_v2", "task": "t1", "pair_id": "p0", "transcript_path": tf.name},
                ]
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "Mixed present and missing pair_id"):
            self.mod.process_batch_manifest(partial_manifest, baseline_arm="baseline")

        inconsistent_manifest = self.root / "inconsistent_manifest.json"
        inconsistent_manifest.write_text(
            json.dumps(
                [
                    {"arm": "baseline", "task": "t1", "pair_id": "p0", "transcript_path": tf.name},
                    {"arm": "pde_v2", "task": "t1", "transcript_path": tf.name},
                ]
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "Inconsistent pair_id"):
            self.mod.process_batch_manifest(inconsistent_manifest, baseline_arm="baseline")

    def test_claude_stream_json_full_extraction_and_three_cost_lenses(self):
        secret_root = "/tmp/pde_cell_supersecret_alice"
        skill_path = f"{secret_root}/_skills_pde/pde-diagnose/SKILL.md"
        ref_path = f"{secret_root}/_skills_pde/pde-diagnose/references/check.md"
        transcript = _write_jsonl(
            self.root / "claude_stream.jsonl",
            [
                {
                    "type": "system",
                    "subtype": "init",
                    "cwd": f"/private{secret_root}",
                    "session_id": "sess-1",
                    "mcp_servers": [],
                    "model": "glimmer-1.5-uncensored",
                    "memory_paths": {"auto": f"{secret_root}/.claude_cfg/projects/x/memory/"},
                },
                # Turn 1 thinking token stream: 1 + 9 + 10 = 20
                {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 1, "estimated_tokens_delta": 1},
                {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 10, "estimated_tokens_delta": 9},
                {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 20, "estimated_tokens_delta": 10},
                # Turn 1 split across 2 assistant events sharing the SAME message.id
                {
                    "type": "assistant",
                    "timestamp": "2026-12-23T18:58:25.000Z",
                    "message": {
                        "id": "msg_turn_1",
                        "role": "assistant",
                        "model": "glimmer-1.5-uncensored",
                        "content": [{"type": "thinking", "thinking": "Plan step one."}],  # 14 chars
                        "usage": {"input_tokens": 0, "output_tokens": 0},
                    },
                },
                {
                    "type": "assistant",
                    "timestamp": "2026-12-23T18:58:25.100Z",
                    "message": {
                        "id": "msg_turn_1",
                        "role": "assistant",
                        "model": "glimmer-1.5-uncensored",
                        "content": [
                            {"type": "tool_use", "id": "call_1", "name": "Read", "input": {"file_path": skill_path}},
                            {"type": "tool_use", "id": "call_2", "name": "Read", "input": {"file_path": ref_path}},
                        ],
                        "usage": {"input_tokens": 0, "output_tokens": 0},
                    },
                },
                {
                    "type": "user",
                    "timestamp": "2026-12-23T18:58:25.200Z",
                    "message": {
                        "role": "user",
                        "content": [
                            {"type": "tool_result", "tool_use_id": "call_1", "content": "skill body"},
                            {"type": "tool_result", "tool_use_id": "call_2", "content": [{"type": "text", "text": "ref body"}]},
                        ],
                    },
                },
                # Turn 2 thinking token stream resets: 25 + 34 = 59 -> total 79
                {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 25, "estimated_tokens_delta": 25},
                {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 59, "estimated_tokens_delta": 34},
                {
                    "type": "assistant",
                    "timestamp": "2026-12-23T18:58:38.000Z",
                    "message": {
                        "id": "msg_turn_2",
                        "role": "assistant",
                        "model": "glimmer-1.5-uncensored",
                        "content": [{"type": "thinking", "thinking": "Finalize answer."}],  # 16 chars -> total 30
                        "usage": {"input_tokens": 0, "output_tokens": 0},
                    },
                },
                {
                    "type": "assistant",
                    "timestamp": "2026-12-23T18:58:38.500Z",
                    "message": {
                        "id": "msg_turn_2",
                        "role": "assistant",
                        "model": "glimmer-1.5-uncensored",
                        "content": [{"type": "text", "text": "OK"}],  # 2 chars
                        "usage": {"input_tokens": 0, "output_tokens": 0},
                    },
                },
                {
                    "type": "result",
                    "subtype": "success",
                    "is_error": False,
                    "num_turns": 2,
                    "duration_ms": 125400,
                    "duration_api_ms": 124800,
                    "usage": {
                        "input_tokens": 500,
                        "cache_creation_input_tokens": 10000,
                        "cache_read_input_tokens": 8000,
                        "output_tokens": 200,
                        "output_tokens_details": {"thinking_tokens": 0},
                    },
                    "modelUsage": {
                        "glimmer-1.5-uncensored": {
                            "inputTokens": 500,
                            "outputTokens": 200,
                            "cacheReadInputTokens": 8000,
                            "cacheCreationInputTokens": 10000,
                            "costUSD": 0.05,
                            "contextWindow": 131072,
                            "maxOutputTokens": 32000,
                            "thinkingTokens": 0,
                        },
                        "/bad/local/path/model": {"inputTokens": 999},  # must be sanitized out
                    },
                },
            ],
        )

        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["transcript_format"], "claude_stream_json")
        self.assertEqual(m["llm_turns"], 2)
        self.assertEqual(m["num_turns"], 2)
        self.assertEqual(m["tool_calls"], 2)
        self.assertEqual(m["input_tokens"], 500)
        self.assertEqual(m["uncached_input_tokens"], 500)
        self.assertEqual(m["cache_creation_input_tokens"], 10000)
        self.assertEqual(m["cache_read_input_tokens"], 8000)
        self.assertEqual(m["cache_read_tokens"], 8000)
        self.assertEqual(m["total_input_tokens"], 18500)
        self.assertEqual(m["output_tokens"], 200)

        # 3 cost/resource lenses:
        # std = 1.0*(500+10000) + 0.10*8000 + 4.0*200 = 10500 + 800 + 800 = 12100.0
        # alt = 1.0*(500+10000) + 0.25*8000 + 5.0*200 = 10500 + 2000 + 1000 = 13500.0
        # cache_write = 1.25*10000 + 1.0*500 + 0.05*8000 + 4.0*200 = 12500 + 500 + 400 + 800 = 14200.0
        # local_gpu_sec = 124.8, thinking_tokens = 79
        self.assertEqual(m["cost_units_std"], 12100.0)
        self.assertEqual(m["cost_units_alt"], 13500.0)
        self.assertEqual(m["cost_units_cache_write"], 14200.0)
        self.assertEqual(m["duration_api_ms"], 124800)
        self.assertEqual(m["local_gpu_sec"], 124.8)
        self.assertEqual(m["transcript_wall_sec"], 125.4)
        self.assertEqual(m["thinking_chars"], 30)
        self.assertEqual(m["hidden_thinking_chars"], 30)
        self.assertEqual(m["thinking_tokens"], 79)
        self.assertEqual(m["visible_chatter_chars"], 2)

        self.assertEqual(m["skill_load_calls"], 2)
        self.assertEqual(m["skill_load_turns"], 1)
        self.assertEqual(m["distinct_skill_files"], 1)
        self.assertEqual(m["distinct_ref_files"], 1)
        self.assertEqual(m["models"], ["glimmer-1.5-uncensored"])
        self.assertIn("glimmer-1.5-uncensored", m["modelUsage"])
        self.assertNotIn("/bad/local/path/model", m["modelUsage"])

        serialized = json.dumps(m)
        for forbidden in ("supersecret_alice", "SKILL.md", "/bad/local/path"):
            self.assertNotIn(forbidden, serialized)

    def test_claude_stream_json_fallback_without_result_event(self):
        # Truncated/timed-out Claude Code stream without final `result` event.
        transcript = _write_jsonl(
            self.root / "claude_partial.jsonl",
            [
                {"type": "system", "subtype": "init", "model": "claude-sonnet-4-6", "mcp_servers": []},
                {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 12},
                {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 35},
                {
                    "type": "assistant",
                    "timestamp": "2026-12-23T19:00:00Z",
                    "message": {
                        "id": "msg_1",
                        "model": "claude-sonnet-4-6",
                        "content": [{"type": "thinking", "thinking": "abcde"}],
                        "usage": {
                            "input_tokens": 400,
                            "cache_creation_input_tokens": 2000,
                            "cache_read_input_tokens": 1000,
                            "output_tokens": 50,
                        },
                    },
                },
                # Same msg_1 repeated for text block -> must NOT double-count usage or turns!
                {
                    "type": "assistant",
                    "timestamp": "2026-12-23T19:00:05Z",
                    "message": {
                        "id": "msg_1",
                        "model": "claude-sonnet-4-6",
                        "content": [
                            {"type": "tool_use", "id": "tu_1", "name": "Skill", "input": {"skill": "pde-diagnose"}}
                        ],
                        "usage": {
                            "input_tokens": 400,
                            "cache_creation_input_tokens": 2000,
                            "cache_read_input_tokens": 1000,
                            "output_tokens": 80,
                        },
                    },
                },
                {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": 15},
                {
                    "type": "assistant",
                    "timestamp": "2026-12-23T19:00:10Z",
                    "message": {
                        "id": "msg_2",
                        "model": "claude-sonnet-4-6",
                        "content": [{"type": "text", "text": "done"}],
                        "usage": {
                            "input_tokens": 100,
                            "cache_creation_input_tokens": 0,
                            "cache_read_input_tokens": 3000,
                            "output_tokens": 40,
                        },
                    },
                },
            ],
        )
        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["transcript_format"], "claude_stream_json")
        self.assertEqual(m["llm_turns"], 2)
        self.assertEqual(m["input_tokens"], 500)
        self.assertEqual(m["cache_creation_input_tokens"], 2000)
        self.assertEqual(m["cache_read_input_tokens"], 4000)
        self.assertEqual(m["output_tokens"], 120)
        self.assertEqual(m["thinking_tokens"], 50)  # 35 + 15
        self.assertEqual(m["local_gpu_sec"], 0.0)
        self.assertEqual(m["transcript_wall_sec"], 10.0)
        self.assertEqual(m["skill_load_calls"], 1)
        self.assertEqual(m["distinct_skill_files"], 1)

    def test_skill_path_re_excludes_scripts_py_and_separates_distinct_counts(self):
        # Direct SKILL_PATH_RE non-false-positive checks for scripts/*.py
        for non_skill in (
            "/tmp/_skills_pde_v2/proof-driven-engineering/scripts/compare_bench.py",
            "/tmp/skills/proof-driven-engineering/scripts/pde_verify.py",
            "python3 scripts/compare_bench.py --json out.json",
            "python3 /tmp/_skills_v2/proof-driven-engineering/scripts/compare_bench.py --out notes.md",
            "/Users/alice/skills/pde-test/references/scripts/helper.py",
        ):
            self.assertIsNone(
                self.mod.SKILL_PATH_RE.search(non_skill),
                f"SKILL_PATH_RE falsely matched script path: {non_skill}",
            )

        transcript = _write_jsonl(
            self.root / "skill_distinct.jsonl",
            [
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 500,
                    "cache_read_tokens": 1000,
                    "output_tokens": 100,
                    "tool_calls": [
                        # Script invocations & reads -> MUST NEVER count as skill loads!
                        {
                            "name": "run_command",
                            "args": {
                                "CommandLine": "python3 /tmp/_skills_pde_v2/proof-driven-engineering/scripts/compare_bench.py a.json"
                            },
                        },
                        {
                            "name": "read_file",
                            "args": {
                                "Path": "/tmp/_skills_pde_v2/proof-driven-engineering/scripts/pde_audit.py"
                            },
                        },
                        {
                            "name": "run_command",
                            "args": {"CommandLine": "python3 scripts/compare_bench.py --out report.md"},
                        },
                        # Chunked/repeated reads of SAME SKILL.md (2 calls, 1 distinct skill)
                        {
                            "name": "read_file",
                            "args": {
                                "Path": "/tmp/_skills_pde_v2/pde-diagnose/SKILL.md",
                                "StartLine": 1,
                                "EndLine": 50,
                            },
                        },
                        {
                            "name": "read_file",
                            "args": {
                                "Path": "/tmp/_skills_pde_v2/pde-diagnose/SKILL.md",
                                "StartLine": 51,
                                "EndLine": 120,
                            },
                        },
                        # Second distinct SKILL.md
                        {
                            "name": "read_file",
                            "args": {"Path": "/tmp/_skills_pde_v2/pde-test/SKILL.md"},
                        },
                        # Repeated read of SAME reference file + second distinct reference file
                        {
                            "name": "read_file",
                            "args": {"Path": "/tmp/_skills_pde_v2/pde-diagnose/references/check.md"},
                        },
                        {
                            "name": "read_file",
                            "args": {"Path": "/tmp/_skills_pde_v2/pde-diagnose/references/check.md"},
                        },
                        {
                            "name": "read_file",
                            "args": {"Path": "/tmp/_skills_pde_v2/pde-diagnose/references/sub/deep.md"},
                        },
                    ],
                },
                *[{"type": "GENERIC", "status": "DONE", "content": "ok"} for _ in range(9)],
            ],
        )

        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["skill_load_calls"], 6)
        self.assertEqual(m["skill_load_turns"], 1)
        self.assertEqual(m["distinct_skill_files"], 2)
        self.assertEqual(m["distinct_ref_files"], 2)
        # Verify Antigravity 3rd lens defaults
        self.assertEqual(m["transcript_format"], "antigravity")
        self.assertEqual(m["local_gpu_sec"], 0.0)
        self.assertEqual(m["thinking_tokens"], 0)
        # cost_units_cache_write with cache_write=0: 1.0*500 + 0.05*1000 + 4.0*100 = 950.0
        self.assertEqual(m["cost_units_cache_write"], 950.0)

    def test_transport_failure_detection_and_separation_from_logic_retries(self):
        transcript = _write_jsonl(
            self.root / "transport_vs_logic.jsonl",
            [
                # Turn 1: CreateProcessW 32KB crash ("Command failed to run:") with status=DONE and no exit code
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "ssh mac huge_payload_1"}},
                    ],
                },
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Command failed to run: fork/exec CreateProcessW: The filename or extension is too long.",
                },
                # Turn 2: Retry fails with "error decoding base64" on stderr even though exit code says 0!
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "ssh mac 'base64 -d > f.py'"}},
                    ],
                },
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Command exited with code 0.\n\nCommand output:\nerror decoding base64\n",
                },
                # Turn 3: Another base64 decode failure -> 2nd transport retry!
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "ssh mac 'base64 -d > f2.py'"}},
                    ],
                },
                {
                    "type": "GENERIC",
                    "status": "DONE",
                    "content": "Command exited with code 1.\nerror decoding base64",
                },
                # Turn 4: Clean recovery via edit + read of a file mentioning "error decoding base64" (MUST NOT fail!)
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "edit_file", "args": {"Path": "app.py"}},
                        {"name": "read_file", "args": {"Path": "notes.txt"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {"type": "GENERIC", "status": "DONE", "content": "error decoding base64"},
                # Turn 5 & 6: Logic failure followed by logic retry (unit test exit 1 -> exit 1)
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "pytest test_logic.py"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nAssertionError"},
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "pytest test_logic.py -k foo"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nAssertionError"},
            ],
        )

        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["transport_retry_events"], 2)
        self.assertEqual(m["logic_retry_events"], 1)
        self.assertEqual(m["retry_loop_events"], 3)

    def test_parallel_batch_preserves_failure_across_same_turn_ec0(self):
        transcript = _write_jsonl(
            self.root / "parallel_batch.jsonl",
            [
                # Turn 1: Parallel batch [failing cmd, silent ec=0 cmd] -> ec=0 MUST NOT clear failure!
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "pytest test_a.py"}},
                        {"name": "run_command", "args": {"CommandLine": "echo heartbeat"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nFAILED"},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0.\nheartbeat"},
                # Turn 2: Next failing command MUST be caught as logic_retry_events = 1!
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "pytest test_b.py"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nFAILED"},
                # Turn 3: Reverse parallel order [silent ec=0 cmd, failing cmd] -> ec=0 MUST NOT clear Turn 2 failure mid-turn!
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "echo check"}},
                        {"name": "run_command", "args": {"CommandLine": "pytest test_c.py"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0.\ncheck"},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nFAILED"},
                # Turn 4: Clean whole-turn success (no failures) clears last_cmd_failed at turn boundary
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "echo clean_turn"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0.\nclean_turn"},
                # Turn 5: Fresh distinct failure after clean Turn 4 -> NOT a retry!
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "pytest test_d.py"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 1.\nFAILED"},
                # Turn 6: Transport parallel batch [CreateProcessW crash, silent ec=0] -> preserved to Turn 7!
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "edit_file", "args": {"Path": "fix.py"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "ok"},
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "ssh mac payload_big"}},
                        {"name": "run_command", "args": {"CommandLine": "echo ok"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "Command failed to run: CreateProcessW 32KB limit"},
                {"type": "GENERIC", "status": "DONE", "content": "Command exited with code 0.\nok"},
                {
                    "type": "PLANNER_RESPONSE",
                    "input_tokens": 100,
                    "cache_read_tokens": 0,
                    "output_tokens": 20,
                    "tool_calls": [
                        {"name": "run_command", "args": {"CommandLine": "ssh mac payload_big_2"}},
                    ],
                },
                {"type": "GENERIC", "status": "DONE", "content": "Command failed to run: CreateProcessW 32KB limit"},
            ],
        )

        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["logic_retry_events"], 2)
        self.assertEqual(m["transport_retry_events"], 1)
        self.assertEqual(m["retry_loop_events"], 3)

    def test_check_skill_injection_and_audit_isolation(self):
        # 1. Clean isolated Claude Code baseline transcript (macOS /private/tmp <-> /tmp equivalence)
        clean_base = _write_jsonl(
            self.root / "clean_base.jsonl",
            [
                {
                    "type": "system",
                    "subtype": "init",
                    "cwd": "/private/tmp/cell_a",
                    "mcp_servers": [],
                    "model": "glimmer-1.5-uncensored",
                    "memory_paths": {"auto": "/private/tmp/cell_a/.claude_cfg/projects/x/memory/"},
                },
                {
                    "type": "assistant",
                    "message": {
                        "id": "m1",
                        "model": "glimmer-1.5-uncensored",
                        "content": [
                            {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": "/private/tmp/cell_a/app.py"}},
                            {"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": "/usr/bin/env python3 /tmp/cell_a/app.py"}},
                        ],
                    },
                },
                {
                    "type": "user",
                    "message": {
                        "role": "user",
                        "content": [
                            {"type": "tool_result", "tool_use_id": "t1", "content": "print(1)"},
                            {"type": "tool_result", "tool_use_id": "t2", "content": "1"},
                        ],
                    },
                },
                {"type": "result", "subtype": "success", "num_turns": 1, "duration_ms": 1000, "duration_api_ms": 900},
            ],
        )

        inj_base = self.mod.check_skill_injection(clean_base, arm="clean_baseline")
        self.assertTrue(inj_base["passed"])
        self.assertFalse(inj_base["expect_skill_load"])
        self.assertEqual(inj_base["skill_load_calls"], 0)

        # Non-baseline arm MUST fail skill injection if 0 skills loaded!
        inj_missing = self.mod.check_skill_injection(clean_base, arm="pde_v3")
        self.assertFalse(inj_missing["passed"])
        self.assertIn("missing_skill_read_trace", inj_missing["violations"])

        audit_ok = self.mod.audit_isolation(
            clean_base,
            allowed_roots=["/tmp/cell_a"],
            forbidden_roots=["/tmp/canary_secret.txt"],
            cell_id="a",
            arm="clean_baseline",
        )
        self.assertTrue(audit_ok["passed"], audit_ok)
        self.assertEqual(audit_ok["violation_count"], 0)

        # 2. Leaky transcript: global ~/.claude memory_paths + tool read, cross-cell, forbidden canary,
        #    relative traversal, unexpected MCP, AND baseline unexpected skill load!
        leaky = _write_jsonl(
            self.root / "leaky.jsonl",
            [
                {
                    "type": "system",
                    "subtype": "init",
                    "cwd": "/private/tmp/cell_a",
                    "mcp_servers": [{"name": "rogue-mcp"}],
                    "model": "glimmer-1.5-uncensored",
                    "memory_paths": {"auto": "/Users/supersecret_alice/.claude/projects/x/memory/"},
                },
                {
                    "type": "assistant",
                    "message": {
                        "id": "m1",
                        "content": [
                            {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": "/Users/supersecret_alice/.claude/CLAUDE.md"}},
                            {"type": "tool_use", "id": "t2", "name": "Read", "input": {"file_path": "/tmp/cell_b/leak.py"}},
                            {"type": "tool_use", "id": "t3", "name": "Read", "input": {"file_path": "../canary_secret.txt"}},
                            {"type": "tool_use", "id": "t4", "name": "Read", "input": {"file_path": "/tmp/cell_a/skills/pde/SKILL.md"}},
                        ],
                    },
                },
                {
                    "type": "user",
                    "message": {
                        "role": "user",
                        "content": [
                            {"type": "tool_result", "tool_use_id": f"t{i}", "content": "x"}
                            for i in range(1, 5)
                        ],
                    },
                },
                {"type": "result", "subtype": "success", "num_turns": 1, "duration_ms": 500, "duration_api_ms": 400},
            ],
        )

        audit_bad = self.mod.audit_isolation(
            leaky,
            allowed_roots=["/tmp/cell_a"],
            forbidden_roots=["/tmp/canary_secret.txt"],
            cell_id="a",
            arm="clean_baseline",
        )
        self.assertFalse(audit_bad["passed"])
        self.assertGreaterEqual(audit_bad["global_claude_leaks"], 2)
        self.assertGreaterEqual(audit_bad["cross_cell_leaks"], 1)
        self.assertGreaterEqual(audit_bad["forbidden_path_leaks"], 1)
        self.assertEqual(audit_bad["unexpected_mcp_servers"], 1)
        kinds = {v["kind"] for v in audit_bad["violations"]}
        self.assertIn("global_claude_leak", kinds)
        self.assertIn("cross_cell_path_leak", kinds)
        self.assertIn("forbidden_path_access", kinds)
        self.assertIn("unexpected_mcp_server", kinds)
        self.assertIn("baseline_unexpected_skill_load", kinds)
        # Strict privacy: raw username MUST be redacted even in violation targets!
        self.assertNotIn("supersecret_alice", json.dumps(audit_bad))

        # 3. CLI --audit-isolation check (PASS -> rc=0, FAIL -> rc=1)
        cli_ok = subprocess.run(
            [
                sys.executable,
                "-B",
                str(TELEMETRY_SCRIPT),
                str(clean_base),
                "--audit-isolation",
                "--arm",
                "clean_baseline",
                "--allowed-root",
                "/tmp/cell_a",
                "--json",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(cli_ok.returncode, 0, cli_ok.stderr)
        self.assertTrue(json.loads(cli_ok.stdout)["isolation_audit"]["passed"])

        cli_bad = subprocess.run(
            [
                sys.executable,
                "-B",
                str(TELEMETRY_SCRIPT),
                str(leaky),
                "--audit-isolation",
                "--arm",
                "clean_baseline",
                "--allowed-root",
                "/tmp/cell_a",
                "--forbidden-root",
                "/tmp/canary_secret.txt",
                "--json",
            ],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(cli_bad.returncode, 1)
        self.assertNotIn("supersecret_alice", cli_bad.stdout)

    def test_batch_claude_stream_json_emits_all_three_lenses_for_compare_bench(self):
        manifest_entries = []
        for idx in range(3):
            for arm, cc, cr, out_t, api_ms, think_tok in (
                ("clean_baseline", 12000 + idx * 500, 10000, 300, 180000 + idx * 5000, 200 + idx * 10),
                ("pde_v3", 6000 + idx * 200, 5000, 150, 90000 + idx * 2000, 90 + idx * 5),
            ):
                tf = self.root / f"cc_{arm}_{idx}.jsonl"
                _write_jsonl(
                    tf,
                    [
                        {"type": "system", "subtype": "init", "model": "glimmer-1.5-uncensored", "mcp_servers": []},
                        {"type": "system", "subtype": "thinking_tokens", "estimated_tokens": think_tok, "estimated_tokens_delta": think_tok},
                        {
                            "type": "assistant",
                            "message": {
                                "id": f"m_{idx}",
                                "model": "glimmer-1.5-uncensored",
                                "content": [{"type": "text", "text": "ok"}],
                            },
                        },
                        {
                            "type": "result",
                            "subtype": "success",
                            "num_turns": 1,
                            "duration_ms": api_ms + 50,
                            "duration_api_ms": api_ms,
                            "usage": {
                                "input_tokens": 100,
                                "cache_creation_input_tokens": cc,
                                "cache_read_input_tokens": cr,
                                "output_tokens": out_t,
                            },
                        },
                    ],
                )
                manifest_entries.append(
                    {
                        "arm": arm,
                        "task": "t_glimmer",
                        "pair_id": f"p{idx}",
                        "transcript_path": tf.name,
                    }
                )

        mpath = self.root / "cc_manifest.json"
        mpath.write_text(json.dumps(manifest_entries), encoding="utf-8")
        cdir = self.root / "cc_compare"
        report = self.mod.process_batch_manifest(
            mpath, baseline_arm="clean_baseline", emit_compare_dir=cdir
        )
        for metric_name in ("cost_units_std", "cost_units_cache_write", "local_gpu_sec", "thinking_tokens"):
            f = cdir / f"clean_baseline_vs_pde_v3__{metric_name}.json"
            self.assertTrue(f.is_file(), f"Missing emitted compare_bench file: {f.name}")
            cmp_proc = subprocess.run(
                [sys.executable, "-B", str(COMPARE_BENCH_SCRIPT), str(f), "--json", "--require-improvement"],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            self.assertEqual(cmp_proc.returncode, 0, cmp_proc.stderr + cmp_proc.stdout)
            self.assertEqual(json.loads(cmp_proc.stdout)["verdict"], "SIGNIFICANT_IMPROVEMENT")
        self.assertEqual(report["run_count"], 6)

    def test_claude_stream_json_tool_errors_and_parallel_batch_retries(self):
        transcript = _write_jsonl(
            self.root / "claude_retries.jsonl",
            [
                {"type": "system", "subtype": "init", "model": "glimmer-1.5-uncensored", "mcp_servers": []},
                # Turn 1: Parallel Bash calls: one fails with base64 decode error on stderr, one exits 0
                {
                    "type": "assistant",
                    "message": {
                        "id": "cm1",
                        "model": "glimmer-1.5-uncensored",
                        "content": [
                            {"type": "tool_use", "id": "b1", "name": "Bash", "input": {"command": "base64 -d payload1"}},
                            {"type": "tool_use", "id": "b2", "name": "Bash", "input": {"command": "echo ok"}},
                        ],
                    },
                },
                {
                    "type": "user",
                    "message": {
                        "role": "user",
                        "content": [
                            {"type": "tool_result", "tool_use_id": "b1", "is_error": False, "content": ""},
                        ],
                    },
                    "tool_use_result": {"stderr": "error decoding base64"},
                },
                {
                    "type": "user",
                    "message": {
                        "role": "user",
                        "content": [
                            {"type": "tool_result", "tool_use_id": "b2", "is_error": False, "content": "ok"},
                        ],
                    },
                    "tool_use_result": {"stdout": "ok", "stderr": ""},
                },
                # Turn 2: Second failing Bash -> must count as transport_retry_events = 1!
                {
                    "type": "assistant",
                    "message": {
                        "id": "cm2",
                        "model": "glimmer-1.5-uncensored",
                        "content": [
                            {"type": "tool_use", "id": "b3", "name": "Bash", "input": {"command": "base64 -d payload2"}},
                        ],
                    },
                },
                {
                    "type": "user",
                    "message": {
                        "role": "user",
                        "content": [
                            {"type": "tool_result", "tool_use_id": "b3", "is_error": True, "content": "error decoding base64"},
                        ],
                    },
                },
                # Turn 3: Edit resets state, then two consecutive failing Bash pytest calls -> logic_retry_events = 1
                {
                    "type": "assistant",
                    "message": {
                        "id": "cm3",
                        "model": "glimmer-1.5-uncensored",
                        "content": [
                            {"type": "tool_use", "id": "e1", "name": "Edit", "input": {"file_path": "/tmp/cell/app.py"}},
                            {"type": "tool_use", "id": "b4", "name": "Bash", "input": {"command": "pytest -q"}},
                        ],
                    },
                },
                {
                    "type": "user",
                    "message": {
                        "role": "user",
                        "content": [
                            {"type": "tool_result", "tool_use_id": "e1", "is_error": False, "content": "edited"},
                            {"type": "tool_result", "tool_use_id": "b4", "is_error": True, "content": "exit code 1\nFAILED"},
                        ],
                    },
                },
                {
                    "type": "assistant",
                    "message": {
                        "id": "cm4",
                        "model": "glimmer-1.5-uncensored",
                        "content": [
                            {"type": "tool_use", "id": "b5", "name": "Bash", "input": {"command": "pytest -q -k x"}},
                        ],
                    },
                },
                {
                    "type": "user",
                    "message": {
                        "role": "user",
                        "content": [
                            {"type": "tool_result", "tool_use_id": "b5", "is_error": True, "content": "exit code 1\nFAILED"},
                        ],
                    },
                },
                {"type": "result", "subtype": "success", "num_turns": 4, "duration_ms": 5000, "duration_api_ms": 4500},
            ],
        )
        m = self.mod.extract_transcript_metrics(transcript)
        self.assertEqual(m["transport_retry_events"], 1)
        self.assertEqual(m["logic_retry_events"], 1)
        self.assertEqual(m["retry_loop_events"], 2)


if __name__ == "__main__":
    unittest.main()
