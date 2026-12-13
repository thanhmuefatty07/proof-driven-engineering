#!/usr/bin/env python3
"""Exact stdlib-only harness transcript telemetry extractor and batch aggregator.

Parses Antigravity/PDE harness `transcript.jsonl` files without emitting any raw
local paths, usernames, or private transcript content in output summaries.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import statistics
import sys
from typing import Any

SCHEMA_VERSION = 1

OVERSIZED_TOOL_OUTPUT_CHARS = 4000

COST_WEIGHTS_STD = {
    "uncached_input": 1.0,
    "cache_read": 0.10,
    "output": 4.0,
}
COST_WEIGHTS_ALT = {
    "uncached_input": 1.0,
    "cache_read": 0.25,
    "output": 5.0,
}

EDIT_TOOLS = frozenset(
    {
        "edit_file",
        "write_file",
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
        "apply_patch",
        "patch_file",
        "create_file",
        "delete_file",
    }
)

COMMAND_TOOLS = frozenset(
    {
        "run_command",
        "run_shell_command",
        "bash",
        "shell",
        "exec",
        "terminal",
        "command",
    }
)

SKILL_PATH_RE = re.compile(
    r"(?:^|[\s\"'=/\\(])(?:SKILL\.md|references[/\\][^\s\"')]+?\.md)(?=$|[\s\"'),:;])|_skills_",
    re.IGNORECASE,
)

EXIT_CODE_PATTERNS = (
    re.compile(r"Command exited with code\s+(-?\d+)", re.IGNORECASE),
    re.compile(r"exited with status\s+(-?\d+)", re.IGNORECASE),
    re.compile(r"exit(?:\s+status|\s+code)\s*[:=]?\s*(-?\d+)", re.IGNORECASE),
    re.compile(r"returncode\s*[:=]\s*(-?\d+)", re.IGNORECASE),
)

ROLLBACK_CMD_RE = re.compile(
    r"(?:^|[;&|(\s])(?:git(?:\s+-[Cc]\s+(?:\"[^\"]+\"|'[^']+'|\S+))*\s+"
    r"(?:checkout\s+(?:[^\s;&|]+\s+)?--|restore\b|reset\b|revert\b)|(?:hg|svn)\s+revert\b)",
    re.IGNORECASE,
)

TEST_CMD_RE = re.compile(
    r"\b(?:pytest|unittest|cargo\s+test|go\s+test|npm\s+test|pnpm\s+test|vitest|jest|harness\.py|rspec|ctest)\b",
    re.IGNORECASE,
)

SAFE_MODEL_RE = re.compile(r"^[A-Za-z0-9._:@-]{1,128}$")

TRUNCATED_ARG_SUFFIX_RE = re.compile(r"\r?\n?<truncated\s+\d+\s+bytes>\s*$", re.IGNORECASE)
JSON_ESCAPE_RE = re.compile(r'\\(["\\/bfnrt]|u[0-9a-fA-F]{4})')
_SIMPLE_JSON_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}
COMMAND_OUTPUT_SPLIT_RE = re.compile(r"\r?\n(?:Command|Log)\s+output\s*:", re.IGNORECASE)

NUMERIC_SUMMARY_METRICS = (
    "llm_turns",
    "tool_calls",
    "tools_per_turn",
    "checkpoint_events",
    "uncached_input_tokens",
    "cache_read_tokens",
    "total_input_tokens",
    "output_tokens",
    "cost_units_std",
    "cost_units_alt",
    "visible_chatter_chars",
    "hidden_thinking_chars",
    "visible_to_thinking_ratio",
    "skill_load_turns",
    "skill_load_calls",
    "retry_loop_events",
    "rollback_events",
    "tool_output_chars_total",
    "oversized_tool_outputs_gt4k",
    "transcript_wall_sec",
)

COMPARE_BENCH_METRICS: tuple[tuple[str, str], ...] = (
    ("cost_units_std", "cost_units"),
    ("cost_units_alt", "cost_units"),
    ("llm_turns", "turns"),
    ("tool_calls", "calls"),
    ("uncached_input_tokens", "tokens"),
    ("total_input_tokens", "tokens"),
    ("output_tokens", "tokens"),
    ("transcript_wall_sec", "seconds"),
)


def _non_neg_int(value: Any) -> int:
    if type(value) is int and value >= 0:
        return value
    if type(value) is float and math.isfinite(value) and value >= 0 and value.is_integer():
        return int(value)
    return 0


def _parse_iso_timestamp(raw: Any) -> datetime | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _sanitize_model_name(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    if not cleaned or "/" in cleaned or "\\" in cleaned:
        return None
    if SAFE_MODEL_RE.match(cleaned):
        return cleaned
    return None


def _unescape_json_fragment(text: str) -> str:
    def _repl(match: re.Match[str]) -> str:
        tok = match.group(1)
        if tok.startswith("u"):
            return chr(int(tok[1:], 16))
        return _SIMPLE_JSON_ESCAPES[tok]

    return JSON_ESCAPE_RE.sub(_repl, text)


def _decode_arg_value(val: Any, *, depth: int = 0) -> Any:
    if depth > 4:
        return val
    if isinstance(val, dict):
        return {k: _decode_arg_value(v, depth=depth + 1) for k, v in val.items()}
    if isinstance(val, list):
        return [_decode_arg_value(item, depth=depth + 1) for item in val]
    if not isinstance(val, str):
        return val
    if val.startswith('"'):
        if val.endswith('"') and len(val) >= 2:
            try:
                parsed = json.loads(val)
            except json.JSONDecodeError:
                pass
            else:
                if isinstance(parsed, str):
                    return parsed
        trunc = TRUNCATED_ARG_SUFFIX_RE.search(val)
        if trunc is not None:
            return _unescape_json_fragment(val[1 : trunc.start()])
    return val


def _coerce_args(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return _decode_arg_value(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {"raw": _decode_arg_value(raw)}
        if isinstance(parsed, dict):
            return _decode_arg_value(parsed)
    return {}


def _extract_strings(obj: Any, *, depth: int = 0) -> list[str]:
    if depth > 4:
        return []
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        out: list[str] = []
        for v in obj.values():
            out.extend(_extract_strings(v, depth=depth + 1))
        return out
    if isinstance(obj, (list, tuple)):
        out = []
        for item in obj:
            out.extend(_extract_strings(item, depth=depth + 1))
        return out
    return []


def _extract_command_text(args: dict[str, Any], entry: dict[str, Any] | None = None) -> str:
    sources = [args]
    if entry is not None:
        sources.append(entry)
    for src in sources:
        for key in ("CommandLine", "command", "cmd", "script", "shell_command"):
            val = _decode_arg_value(src.get(key))
            if isinstance(val, str) and val.strip():
                return val.strip()
        for key, val in src.items():
            if isinstance(key, str) and key.lower() in {"commandline", "command", "cmd"}:
                decoded = _decode_arg_value(val)
                if isinstance(decoded, str) and decoded.strip():
                    return decoded.strip()
    return ""


def _extract_file_key(args: dict[str, Any], entry: dict[str, Any] | None = None) -> str:
    sources = [args]
    if entry is not None:
        sources.append(entry)
    for src in sources:
        for key in ("Path", "path", "TargetFile", "file_path", "AbsolutePath", "filename", "file"):
            val = _decode_arg_value(src.get(key))
            if isinstance(val, str) and val.strip():
                return val.strip().replace("\\", "/").lower()
    return ""


def _extract_exit_code(entry: dict[str, Any], output_text: str) -> int | None:
    for key in ("exit_code", "returncode", "exitCode", "return_code"):
        val = entry.get(key)
        if type(val) is int:
            return val
    # Check Antigravity run_command metadata header before Command/Log output first
    # so log snippets mentioning "exit code 1" inside stdout do not override code 0.
    split_match = COMMAND_OUTPUT_SPLIT_RE.search(output_text)
    if split_match is not None:
        header = output_text[: split_match.start()]
        for pat in EXIT_CODE_PATTERNS:
            m = pat.search(header)
            if m:
                try:
                    return int(m.group(1))
                except ValueError:
                    pass
    for pat in EXIT_CODE_PATTERNS:
        m = pat.search(output_text)
        if m:
            try:
                return int(m.group(1))
            except ValueError:
                pass
    return None


def _is_skill_load(tool_name: str, args: dict[str, Any], fallback_text: str) -> bool:
    lower_name = tool_name.lower()
    if lower_name in EDIT_TOOLS:
        return False
    candidates = _extract_strings(args)
    if candidates:
        return any(SKILL_PATH_RE.search(s) is not None for s in candidates)
    if not lower_name and fallback_text:
        return SKILL_PATH_RE.search(fallback_text) is not None
    return False


def _canonical_args_sig(args: dict[str, Any]) -> str:
    if not args:
        return ""
    try:
        return json.dumps(args, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    except TypeError:
        return repr(sorted((str(k), str(v)) for k, v in args.items()))


def _extract_output_text(entry: dict[str, Any]) -> str:
    for key in ("content", "output", "result"):
        val = entry.get(key)
        if isinstance(val, str):
            return val
    err = entry.get("error")
    if isinstance(err, str):
        return err
    return ""


def extract_transcript_metrics(transcript_path: Path | str) -> dict[str, Any]:
    """Parse a single transcript.jsonl file and return anonymized telemetry metrics."""
    path = Path(transcript_path)

    llm_turns = 0
    tool_calls_total = 0
    checkpoint_events = 0
    uncached_input_tokens = 0
    cache_read_tokens = 0
    output_tokens = 0
    visible_chatter_chars = 0
    hidden_thinking_chars = 0

    skill_load_calls = 0
    skill_load_turn_ids: set[int] = set()

    retry_loop_events = 0
    rollback_events = 0
    tool_output_chars_total = 0
    oversized_tool_outputs_gt4k = 0
    malformed_lines = 0

    models_seen: set[str] = set()
    timestamps: list[datetime] = []

    # Pending tool calls emitted by PLANNER_RESPONSE awaiting paired GENERIC outputs.
    pending_calls: list[dict[str, Any]] = []

    # Mechanical retry-loop and rollback trackers (never exported).
    last_cmd_failed = False
    failed_sigs_since_edit: set[tuple[str, str]] = set()
    edited_any_file = False
    saw_test_failure = False
    post_failure_rewrites: dict[str, int] = {}
    tripped_rewrite_files: set[str] = set()

    def process_tool_event(
        *,
        turn_id: int,
        tool_name: str,
        args: dict[str, Any],
        entry: dict[str, Any] | None,
        output_text: str,
    ) -> None:
        nonlocal skill_load_calls, retry_loop_events, rollback_events
        nonlocal last_cmd_failed, edited_any_file, saw_test_failure

        lower_name = tool_name.lower()

        if _is_skill_load(lower_name, args, output_text):
            skill_load_calls += 1
            skill_load_turn_ids.add(turn_id)

        cmd_text = _extract_command_text(args, entry)
        is_edit = lower_name in EDIT_TOOLS
        exit_code = _extract_exit_code(entry, output_text) if entry is not None else None
        is_command = (
            lower_name in COMMAND_TOOLS
            or bool(cmd_text)
            or (not lower_name and not is_edit and exit_code is not None)
        )

        status_str = str(entry.get("status", "")).upper() if entry is not None else ""
        has_error_field = bool(entry.get("error")) if entry is not None else False
        failed = (
            status_str == "ERROR"
            or has_error_field
            or (is_command and exit_code is not None and exit_code != 0)
            or ("Encountered error in tool execution:" in output_text)
        )

        if is_command and cmd_text and ROLLBACK_CMD_RE.search(cmd_text):
            rollback_events += 1

        if is_edit:
            fkey = _extract_file_key(args, entry)
            sig = (lower_name, _canonical_args_sig(args) or fkey)
            if failed:
                if sig[1] and sig in failed_sigs_since_edit:
                    retry_loop_events += 1
                if sig[1]:
                    failed_sigs_since_edit.add(sig)
            else:
                edited_any_file = True
                last_cmd_failed = False
                failed_sigs_since_edit.clear()
                if saw_test_failure and fkey:
                    count = post_failure_rewrites.get(fkey, 0) + 1
                    post_failure_rewrites[fkey] = count
                    if count >= 3 and fkey not in tripped_rewrite_files:
                        rollback_events += 1
                        tripped_rewrite_files.add(fkey)
            return

        if is_command:
            norm_cmd = " ".join(cmd_text.split())
            sig = (lower_name or "command", norm_cmd)
            is_test_like = bool(cmd_text and TEST_CMD_RE.search(cmd_text))
            if failed:
                if last_cmd_failed or (norm_cmd and sig in failed_sigs_since_edit):
                    retry_loop_events += 1
                last_cmd_failed = True
                if norm_cmd:
                    failed_sigs_since_edit.add(sig)
                if is_test_like or edited_any_file:
                    saw_test_failure = True
            else:
                last_cmd_failed = False
                if is_test_like:
                    saw_test_failure = False
                    post_failure_rewrites.clear()
                    tripped_rewrite_files.clear()
            return

        # Other non-edit, non-command tool (read_file, grep_search, etc.)
        args_sig = _canonical_args_sig(args)
        sig = (lower_name or "tool", args_sig)
        if failed:
            if args_sig and sig in failed_sigs_since_edit:
                retry_loop_events += 1
            if args_sig:
                failed_sigs_since_edit.add(sig)
        else:
            # Successful inspection breaks a blind consecutive-command streak,
            # while preserving identical-signature failure memory until an edit occurs.
            last_cmd_failed = False

    with path.open("r", encoding="utf-8-sig", errors="replace") as stream:
        for raw_line in stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                malformed_lines += 1
                continue
            if not isinstance(entry, dict):
                malformed_lines += 1
                continue

            ts = _parse_iso_timestamp(entry.get("created_at") or entry.get("timestamp"))
            if ts is not None:
                timestamps.append(ts)

            etype = str(entry.get("type", "")).upper()

            if etype == "CHECKPOINT":
                checkpoint_events += 1
                continue

            if etype == "PLANNER_RESPONSE":
                # Flush any unmatched pending calls from an earlier turn before queuing new ones.
                while pending_calls:
                    leftover = pending_calls.pop(0)
                    process_tool_event(
                        turn_id=leftover["turn_id"],
                        tool_name=leftover["name"],
                        args=leftover["args"],
                        entry=None,
                        output_text="",
                    )

                llm_turns += 1
                uncached_input_tokens += _non_neg_int(entry.get("input_tokens"))
                cache_read_tokens += _non_neg_int(entry.get("cache_read_tokens"))
                output_tokens += _non_neg_int(entry.get("output_tokens"))

                content = entry.get("content")
                if isinstance(content, str):
                    visible_chatter_chars += len(content)

                thinking = entry.get("thinking")
                if isinstance(thinking, str):
                    hidden_thinking_chars += len(thinking)

                model_name = _sanitize_model_name(entry.get("model"))
                if model_name:
                    models_seen.add(model_name)

                raw_tcs = entry.get("tool_calls")
                if isinstance(raw_tcs, list):
                    for tc in raw_tcs:
                        if not isinstance(tc, dict):
                            continue
                        tc_name = str(tc.get("name") or tc.get("tool") or "").strip()
                        tc_args = _coerce_args(tc.get("args") if "args" in tc else tc.get("arguments"))
                        tool_calls_total += 1
                        pending_calls.append(
                            {
                                "turn_id": llm_turns,
                                "name": tc_name,
                                "args": tc_args,
                            }
                        )
                continue

            if etype == "GENERIC":
                output_text = _extract_output_text(entry)
                tool_output_chars_total += len(output_text)

                truncated = entry.get("truncated_fields")
                is_truncated_content = isinstance(truncated, list) and "content" in truncated
                if len(output_text) > OVERSIZED_TOOL_OUTPUT_CHARS or is_truncated_content:
                    oversized_tool_outputs_gt4k += 1

                explicit_name = str(
                    entry.get("tool_name") or entry.get("tool") or entry.get("name") or ""
                ).strip()
                explicit_args = _coerce_args(
                    entry.get("args")
                    if "args" in entry
                    else (entry.get("arguments") if "arguments" in entry else entry.get("input"))
                )

                if pending_calls:
                    paired = pending_calls.pop(0)
                    call_turn = paired["turn_id"]
                    call_name = explicit_name or paired["name"]
                    call_args = explicit_args or paired["args"]
                else:
                    tool_calls_total += 1
                    call_turn = llm_turns if llm_turns > 0 else 0
                    call_name = explicit_name
                    call_args = explicit_args

                process_tool_event(
                    turn_id=call_turn,
                    tool_name=call_name,
                    args=call_args,
                    entry=entry,
                    output_text=output_text,
                )
                continue

    # Flush any trailing unpaired tool calls.
    while pending_calls:
        leftover = pending_calls.pop(0)
        process_tool_event(
            turn_id=leftover["turn_id"],
            tool_name=leftover["name"],
            args=leftover["args"],
            entry=None,
            output_text="",
        )

    total_input_tokens = uncached_input_tokens + cache_read_tokens
    cost_units_std = round(
        COST_WEIGHTS_STD["uncached_input"] * uncached_input_tokens
        + COST_WEIGHTS_STD["cache_read"] * cache_read_tokens
        + COST_WEIGHTS_STD["output"] * output_tokens,
        4,
    )
    cost_units_alt = round(
        COST_WEIGHTS_ALT["uncached_input"] * uncached_input_tokens
        + COST_WEIGHTS_ALT["cache_read"] * cache_read_tokens
        + COST_WEIGHTS_ALT["output"] * output_tokens,
        4,
    )

    tools_per_turn = round(tool_calls_total / llm_turns, 4) if llm_turns > 0 else 0.0
    if hidden_thinking_chars > 0:
        visible_to_thinking_ratio: float | None = round(
            visible_chatter_chars / hidden_thinking_chars, 4
        )
    elif visible_chatter_chars == 0:
        visible_to_thinking_ratio = 0.0
    else:
        visible_to_thinking_ratio = None

    if len(timestamps) >= 2:
        wall_sec: float | None = round((max(timestamps) - min(timestamps)).total_seconds(), 3)
    elif len(timestamps) == 1:
        wall_sec = 0.0
    else:
        wall_sec = None

    return {
        "schema_version": SCHEMA_VERSION,
        "llm_turns": llm_turns,
        "tool_calls": tool_calls_total,
        "tools_per_turn": tools_per_turn,
        "checkpoint_events": checkpoint_events,
        "uncached_input_tokens": uncached_input_tokens,
        "cache_read_tokens": cache_read_tokens,
        "total_input_tokens": total_input_tokens,
        "output_tokens": output_tokens,
        "cost_units_std": cost_units_std,
        "cost_units_alt": cost_units_alt,
        "visible_chatter_chars": visible_chatter_chars,
        "hidden_thinking_chars": hidden_thinking_chars,
        "visible_to_thinking_ratio": visible_to_thinking_ratio,
        "skill_load_turns": len(skill_load_turn_ids),
        "skill_load_calls": skill_load_calls,
        "retry_loop_events": retry_loop_events,
        "rollback_events": rollback_events,
        "tool_output_chars_total": tool_output_chars_total,
        "oversized_tool_outputs_gt4k": oversized_tool_outputs_gt4k,
        "transcript_wall_sec": wall_sec,
        "malformed_lines": malformed_lines,
        "models": sorted(models_seen),
    }


def _summarize_values(values: list[float]) -> dict[str, float | int]:
    if not values:
        return {"n": 0, "sum": 0.0, "mean": 0.0, "median": 0.0, "min": 0.0, "max": 0.0}
    ordered = sorted(values)
    return {
        "n": len(ordered),
        "sum": round(sum(ordered), 4),
        "mean": round(statistics.fmean(ordered), 4),
        "median": round(statistics.median(ordered), 4),
        "min": round(ordered[0], 4),
        "max": round(ordered[-1], 4),
    }


def _aggregate_runs(runs: list[dict[str, Any]]) -> dict[str, Any]:
    metrics_agg: dict[str, Any] = {}
    for key in NUMERIC_SUMMARY_METRICS:
        vals = [
            float(r["metrics"][key])
            for r in runs
            if r["metrics"].get(key) is not None and type(r["metrics"][key]) in (int, float)
        ]
        metrics_agg[key] = _summarize_values(vals)
    return {
        "run_count": len(runs),
        "metrics": metrics_agg,
    }


def _safe_slug(name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip())
    return slug.strip("_") or "arm"


def _validate_pair_ids(runs: list[dict[str, Any]]) -> None:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    tasks_has_pair_id: dict[str, set[bool]] = {}
    for run in runs:
        grouped.setdefault((run["arm"], run["task"]), []).append(run)
    for (arm, task), bucket in grouped.items():
        present_flags = [r.get("pair_id") is not None for r in bucket]
        if any(present_flags) and not all(present_flags):
            raise ValueError(
                f"Mixed present and missing pair_id within arm={arm!r}, task={task!r}"
            )
        has_ids = all(present_flags)
        tasks_has_pair_id.setdefault(task, set()).add(has_ids)
        if has_ids:
            seen_ids: set[str] = set()
            for r in bucket:
                pid = str(r["pair_id"]).strip()
                if not pid:
                    raise ValueError(f"Empty pair_id within arm={arm!r}, task={task!r}")
                if pid in seen_ids:
                    raise ValueError(
                        f"Duplicate pair_id {pid!r} within arm={arm!r}, task={task!r}"
                    )
                seen_ids.add(pid)
    for task, modes in tasks_has_pair_id.items():
        if len(modes) > 1:
            raise ValueError(
                f"Inconsistent pair_id usage across arms for task={task!r}"
            )


def _build_compare_bench_records(
    runs: list[dict[str, Any]],
    *,
    baseline_arm: str,
    candidate_arms: list[str],
    min_effect_pct: float = 2.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Build compare_bench.py-compatible paired single records and multi-task suites."""
    _validate_pair_ids(runs)
    # Group runs by (arm, task) preserving manifest order (or pair_id order if provided).
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    tasks_ordered: list[str] = []
    for run in runs:
        arm = run["arm"]
        task = run["task"]
        if task not in tasks_ordered:
            tasks_ordered.append(task)
        grouped.setdefault((arm, task), []).append(run)

    for bucket in grouped.values():
        if all(r.get("pair_id") is not None for r in bucket):
            bucket.sort(key=lambda r: str(r["pair_id"]).strip())

    single_records: list[dict[str, Any]] = []
    suite_records: list[dict[str, Any]] = []

    for cand_arm in candidate_arms:
        if cand_arm == baseline_arm:
            continue
        for metric_name, unit in COMPARE_BENCH_METRICS:
            all_base: list[float] = []
            all_cand: list[float] = []
            paired_labels: list[str] = []
            suite_tasks: list[dict[str, Any]] = []

            for task in tasks_ordered:
                b_runs = grouped.get((baseline_arm, task), [])
                c_runs = grouped.get((cand_arm, task), [])
                if not b_runs or not c_runs:
                    continue

                b_has_ids = all(r.get("pair_id") is not None for r in b_runs)
                c_has_ids = all(r.get("pair_id") is not None for r in c_runs)

                if b_has_ids and c_has_ids:
                    b_by_id = {str(r["pair_id"]).strip(): r for r in b_runs}
                    c_by_id = {str(r["pair_id"]).strip(): r for r in c_runs}
                    aligned_pairs = [
                        (f"{task}#{pid}", b_by_id[pid], c_by_id[pid])
                        for pid in sorted(b_by_id.keys() & c_by_id.keys())
                    ]
                else:
                    n_pair = min(len(b_runs), len(c_runs))
                    aligned_pairs = [
                        (f"{task}#{idx + 1}", b_runs[idx], c_runs[idx])
                        for idx in range(n_pair)
                    ]

                if not aligned_pairs:
                    continue

                task_b: list[float] = []
                task_c: list[float] = []
                for pair_label, b_run, c_run in aligned_pairs:
                    bv = b_run["metrics"].get(metric_name)
                    cv = c_run["metrics"].get(metric_name)
                    if (
                        type(bv) in (int, float)
                        and type(cv) in (int, float)
                        and math.isfinite(float(bv))
                        and math.isfinite(float(cv))
                        and float(bv) > 0.0
                        and float(cv) > 0.0
                    ):
                        task_b.append(float(bv))
                        task_c.append(float(cv))
                        all_base.append(float(bv))
                        all_cand.append(float(cv))
                        paired_labels.append(pair_label)

                if len(task_b) >= 3:
                    suite_tasks.append(
                        {
                            "id": task,
                            "metric": metric_name,
                            "unit": unit,
                            "direction": "lower_is_better",
                            "paired": True,
                            "min_effect_pct": min_effect_pct,
                            "baseline": {
                                "label": baseline_arm,
                                "unit": unit,
                                "samples": task_b,
                            },
                            "candidate": {
                                "label": cand_arm,
                                "unit": unit,
                                "samples": task_c,
                            },
                        }
                    )

            if len(all_base) >= 3:
                single_records.append(
                    {
                        "schema_version": 1,
                        "metric": metric_name,
                        "unit": unit,
                        "direction": "lower_is_better",
                        "paired": True,
                        "min_effect_pct": min_effect_pct,
                        "baseline": {
                            "label": baseline_arm,
                            "unit": unit,
                            "samples": all_base,
                        },
                        "candidate": {
                            "label": cand_arm,
                            "unit": unit,
                            "samples": all_cand,
                        },
                        "metadata": {
                            "pair_count": len(all_base),
                            "pairs": paired_labels,
                        },
                    }
                )

            if len(suite_tasks) >= 2:
                suite_records.append(
                    {
                        "schema_version": 1,
                        "suite": f"{baseline_arm}_vs_{cand_arm}_{metric_name}",
                        "direction": "lower_is_better",
                        "paired": True,
                        "min_effect_pct": min_effect_pct,
                        "tasks": suite_tasks,
                    }
                )

    return single_records, suite_records


def process_batch_manifest(
    manifest_path: Path | str,
    *,
    baseline_arm: str | None = None,
    candidate_arms: list[str] | None = None,
    emit_compare_dir: Path | str | None = None,
    min_effect_pct: float = 2.0,
) -> dict[str, Any]:
    """Process a batch manifest into anonymized aggregates + compare_bench paired payloads."""
    mpath = Path(manifest_path).resolve(strict=True)
    raw = json.loads(mpath.read_text(encoding="utf-8-sig"))

    manifest_baseline: str | None = None
    manifest_min_effect = min_effect_pct
    if isinstance(raw, list):
        entries = raw
    elif isinstance(raw, dict):
        entries = raw.get("runs") or raw.get("entries") or raw.get("transcripts")
        if not isinstance(entries, list):
            raise ValueError("Batch manifest object must contain a list under 'runs', 'entries', or 'transcripts'")
        if isinstance(raw.get("baseline_arm"), str) and raw["baseline_arm"].strip():
            manifest_baseline = raw["baseline_arm"].strip()
        if type(raw.get("min_effect_pct")) in (int, float):
            manifest_min_effect = float(raw["min_effect_pct"])
    else:
        raise ValueError("Batch manifest must be a JSON list or object")

    runs: list[dict[str, Any]] = []
    arms_order: list[str] = []
    tasks_order: list[str] = []

    for idx, item in enumerate(entries):
        if not isinstance(item, dict):
            raise ValueError(f"Manifest entry {idx} must be a JSON object")
        arm = item.get("arm")
        task = item.get("task")
        tpath_raw = item.get("transcript_path")
        if not isinstance(arm, str) or not arm.strip():
            raise ValueError(f"Manifest entry {idx} missing non-empty 'arm'")
        if not isinstance(task, str) or not task.strip():
            raise ValueError(f"Manifest entry {idx} missing non-empty 'task'")
        if not isinstance(tpath_raw, str) or not tpath_raw.strip():
            raise ValueError(f"Manifest entry {idx} missing non-empty 'transcript_path'")

        arm_clean = arm.strip()
        task_clean = task.strip()
        tpath = Path(tpath_raw)
        if not tpath.is_absolute():
            tpath = (mpath.parent / tpath).resolve()

        metrics = extract_transcript_metrics(tpath)
        run_record: dict[str, Any] = {
            "arm": arm_clean,
            "task": task_clean,
            "run_index": idx + 1,
            "metrics": metrics,
        }
        if item.get("pair_id") is not None:
            run_record["pair_id"] = str(item["pair_id"])
        runs.append(run_record)

        if arm_clean not in arms_order:
            arms_order.append(arm_clean)
        if task_clean not in tasks_order:
            tasks_order.append(task_clean)

    _validate_pair_ids(runs)

    by_arm: dict[str, Any] = {}
    by_arm_task: dict[str, dict[str, Any]] = {}
    for arm in arms_order:
        arm_runs = [r for r in runs if r["arm"] == arm]
        by_arm[arm] = _aggregate_runs(arm_runs)
        by_arm_task[arm] = {}
        for task in tasks_order:
            task_runs = [r for r in arm_runs if r["task"] == task]
            if task_runs:
                by_arm_task[arm][task] = _aggregate_runs(task_runs)

    chosen_baseline = (
        baseline_arm
        or manifest_baseline
        or ("baseline" if "baseline" in arms_order else (arms_order[0] if arms_order else ""))
    )
    chosen_candidates = (
        list(candidate_arms)
        if candidate_arms
        else [a for a in arms_order if a != chosen_baseline]
    )

    compare_records: list[dict[str, Any]] = []
    compare_suites: list[dict[str, Any]] = []
    if chosen_baseline and chosen_candidates:
        compare_records, compare_suites = _build_compare_bench_records(
            runs,
            baseline_arm=chosen_baseline,
            candidate_arms=chosen_candidates,
            min_effect_pct=manifest_min_effect,
        )

    emitted_files: list[str] = []
    if emit_compare_dir is not None:
        out_dir = Path(emit_compare_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for rec in compare_records:
            b_slug = _safe_slug(str(rec["baseline"]["label"]))
            c_slug = _safe_slug(str(rec["candidate"]["label"]))
            m_slug = _safe_slug(str(rec["metric"]))
            fname = f"{b_slug}_vs_{c_slug}__{m_slug}.json"
            (out_dir / fname).write_text(
                json.dumps(rec, indent=2, allow_nan=False) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            emitted_files.append(fname)
        for suite in compare_suites:
            fname = f"{_safe_slug(str(suite['suite']))}__suite.json"
            (out_dir / fname).write_text(
                json.dumps(suite, indent=2, allow_nan=False) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            emitted_files.append(fname)

    return {
        "schema_version": SCHEMA_VERSION,
        "run_count": len(runs),
        "arms": arms_order,
        "tasks": tasks_order,
        "baseline_arm": chosen_baseline,
        "runs": runs,
        "by_arm": by_arm,
        "by_arm_task": by_arm_task,
        "compare_bench_records": compare_records,
        "compare_bench_suites": compare_suites,
        "emitted_compare_files": emitted_files,
    }


def _format_single_text(metrics: dict[str, Any]) -> str:
    lines = [
        f"Transcript telemetry (schema v{metrics['schema_version']}):",
        f"  turns={metrics['llm_turns']} tool_calls={metrics['tool_calls']} "
        f"tools/turn={metrics['tools_per_turn']} checkpoints={metrics['checkpoint_events']}",
        f"  tokens: uncached_in={metrics['uncached_input_tokens']} "
        f"cache_read={metrics['cache_read_tokens']} total_in={metrics['total_input_tokens']} "
        f"out={metrics['output_tokens']}",
        f"  cost_units: std={metrics['cost_units_std']} alt={metrics['cost_units_alt']}",
        f"  chatter: visible_chars={metrics['visible_chatter_chars']} "
        f"thinking_chars={metrics['hidden_thinking_chars']} "
        f"ratio={metrics['visible_to_thinking_ratio']}",
        f"  skills: load_turns={metrics['skill_load_turns']} load_calls={metrics['skill_load_calls']}",
        f"  friction: retry_loops={metrics['retry_loop_events']} rollbacks={metrics['rollback_events']}",
        f"  tool_outputs: total_chars={metrics['tool_output_chars_total']} "
        f"oversized_gt4k={metrics['oversized_tool_outputs_gt4k']}",
        f"  wall_sec={metrics['transcript_wall_sec']} malformed_lines={metrics['malformed_lines']}",
    ]
    return "\n".join(lines)


def _format_batch_text(report: dict[str, Any]) -> str:
    lines = [
        f"Batch telemetry summary ({report['run_count']} runs across {len(report['arms'])} arms, "
        f"{len(report['tasks'])} tasks):",
    ]
    for arm in report["arms"]:
        arm_m = report["by_arm"][arm]["metrics"]
        lines.append(
            f"  [{arm}] n={report['by_arm'][arm]['run_count']} "
            f"med_cost_std={arm_m['cost_units_std']['median']} "
            f"med_cost_alt={arm_m['cost_units_alt']['median']} "
            f"med_turns={arm_m['llm_turns']['median']} "
            f"retries={arm_m['retry_loop_events']['sum']} "
            f"rollbacks={arm_m['rollback_events']['sum']}"
        )
    if report["emitted_compare_files"]:
        lines.append(f"  emitted compare_bench files: {len(report['emitted_compare_files'])}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract anonymized real-activity harness telemetry from transcript.jsonl files"
    )
    parser.add_argument("transcript", nargs="?", type=Path, help="Path to a single transcript.jsonl file")
    parser.add_argument("--batch", type=Path, help="Path to batch manifest JSON ({arm, task, transcript_path})")
    parser.add_argument("--emit-compare-dir", type=Path, help="Directory to write compare_bench.py paired JSON files")
    parser.add_argument("--baseline-arm", type=str, help="Baseline arm label for paired compare_bench output")
    parser.add_argument(
        "--candidate-arm",
        action="append",
        dest="candidate_arms",
        help="Candidate arm label(s) for paired compare_bench output",
    )
    parser.add_argument("--min-effect-pct", type=float, default=2.0, help="min_effect_pct for compare_bench payloads")
    parser.add_argument("--json", action="store_true", help="Emit deterministic JSON output")
    args = parser.parse_args(argv)

    if bool(args.transcript) == bool(args.batch):
        print("Provide either a single <transcript.jsonl> path OR --batch <manifest.json>", file=sys.stderr)
        return 2

    try:
        if args.batch:
            report = process_batch_manifest(
                args.batch,
                baseline_arm=args.baseline_arm,
                candidate_arms=args.candidate_arms,
                emit_compare_dir=args.emit_compare_dir,
                min_effect_pct=args.min_effect_pct,
            )
            if args.json:
                print(json.dumps(report, indent=2, allow_nan=False))
            else:
                print(_format_batch_text(report))
        else:
            assert args.transcript is not None
            metrics = extract_transcript_metrics(args.transcript)
            if args.json:
                print(json.dumps(metrics, indent=2, allow_nan=False))
            else:
                print(_format_single_text(metrics))
    except (OSError, ValueError) as exc:
        print(f"Telemetry extraction failed ({type(exc).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
