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


if __name__ == "__main__":
    unittest.main()
