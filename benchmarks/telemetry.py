#!/usr/bin/env python3
"""Exact stdlib-only harness transcript telemetry extractor and batch aggregator.

Auto-detects and parses BOTH Antigravity/PDE `transcript*.jsonl` files AND
Claude Code `--output-format stream-json --verbose` JSONL files without emitting
any raw local paths, usernames, or private transcript content in outputs.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import posixpath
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
COST_WEIGHTS_CACHE_WRITE = {
    "cache_write": 1.25,
    "uncached_input": 1.0,
    "cache_read": 0.05,
    "output": 4.0,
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
        # Claude Code edit/write tools
        "edit",
        "write",
        "multiedit",
        "notebookedit",
        "str_replace_editor",
        "str_replace_based_edit_tool",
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
        "powershell",
    }
)

FILE_ACCESS_TOOLS = frozenset(
    {
        "read_file",
        "view_file",
        "view_file_outline",
        "view_code_item",
        "list_dir",
        "find_by_name",
        "grep_search",
        "read",
        "glob",
        "grep",
        "ls",
    }
    | EDIT_TOOLS
)

SKILL_SCRIPT_EXCLUDE_RE = re.compile(
    r"(?:^|[\s\"'=/\\(])scripts[/\\][^\s\"')]*?\.py(?=$|[\s\"'),:;])",
    re.IGNORECASE,
)

# Matches SKILL.md, references/*.md, or markdown files under _skills_<...>/,
# while strictly excluding scripts/*.py (e.g. compare_bench.py / pde_*.py).
SKILL_PATH_RE = re.compile(
    r"(?:^|[\s\"'=/\\(])(?:"
    r"SKILL\.md"
    r"|references[/\\](?:(?![/\\]?scripts[/\\])[^\s\"')])+?\.md"
    r"|_skills_(?:(?![/\\]scripts[/\\])[^\s\"')])+?\.md"
    r")(?=$|[\s\"'),:;])",
    re.IGNORECASE,
)

REF_PATH_RE = re.compile(
    r"(?:^|/)references/(?!scripts/).+\.md$",
    re.IGNORECASE,
)

EXIT_CODE_PATTERNS = (
    re.compile(r"Command exited with code\s+(-?\d+)", re.IGNORECASE),
    re.compile(r"exited with status\s+(-?\d+)", re.IGNORECASE),
    re.compile(r"exit(?:\s+status|\s+code)\s*[:=]?\s*(-?\d+)", re.IGNORECASE),
    re.compile(r"returncode\s*[:=]\s*(-?\d+)", re.IGNORECASE),
)

COMMAND_FAILED_TO_RUN_RE = re.compile(r"Command failed to run\s*:", re.IGNORECASE)
BASE64_DECODE_ERROR_RE = re.compile(
    r"(?:error decoding base64|base64:\s*invalid\s+(?:input|character))",
    re.IGNORECASE,
)
SSH_TRANSPORT_ERROR_RE = re.compile(
    r"(?:ssh:\s*connect to host|ssh:\s*Could not resolve hostname|"
    r"Connection closed by remote host|kex_exchange_identification|"
    r"Permission denied \(publickey\))",
    re.IGNORECASE,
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

PATH_TOKEN_RE = re.compile(r"[^\s\"'(),;<>|&`]+")
ABS_PATH_IN_CMD_RE = re.compile(
    r"(?:(?<=[\s\"'=:(])|^)((?:~[/\\]|[A-Za-z]:[/\\]|/)[^\s\"'(),;<>|&`]+)"
)
GLOBAL_CLAUDE_PATH_RE = re.compile(
    r"(?:"
    r"(?:^|[\s\"'=:(])~[/\\]\.claude(?=$|[/\\:\s\"'),;])"
    r"|\$\{?HOME\}?[/\\]\.claude(?=$|[/\\:\s\"'),;])"
    r"|(?:^|[\s\"'=:(])/(?:Users|home)/[^/\s\"'(),;]+/\.claude(?=$|[/\\:\s\"'),;])"
    r"|(?:^|[\s\"'=:(])[A-Za-z]:[/\\]Users[/\\][^/\\\s\"'(),;]+[/\\]\.claude(?=$|[/\\:\s\"'),;])"
    r")",
    re.IGNORECASE,
)
REDACT_UNIX_HOME_RE = re.compile(r"(/(?:Users|home)/)([^/\s\"'(),;]+)", re.IGNORECASE)
REDACT_WIN_HOME_RE = re.compile(r"([A-Za-z]:[/\\]Users[/\\])([^/\\\s\"'(),;]+)", re.IGNORECASE)

BENIGN_CMD_ABS_PREFIXES = (
    "/dev/",
    "/bin/",
    "/sbin/",
    "/usr/bin/",
    "/usr/sbin/",
    "/usr/local/bin/",
    "/usr/lib/",
    "/usr/share/",
    "/opt/homebrew/",
    "/system/",
    "/library/",
    "/etc/ssl/",
    "/proc/",
)

ANTIGRAVITY_EVENT_TYPES = frozenset(
    {"PLANNER_RESPONSE", "GENERIC", "USER_INPUT", "CHECKPOINT"}
)
CLAUDE_STREAM_EVENT_TYPES = frozenset(
    {"system", "assistant", "user", "result", "stream_event", "rate_limit_event"}
)

BASELINE_ARM_NAMES = frozenset(
    {"baseline", "clean_baseline", "no_skill", "noskill", "none", "control"}
)

NUMERIC_SUMMARY_METRICS = (
    "llm_turns",
    "num_turns",
    "tool_calls",
    "tools_per_turn",
    "checkpoint_events",
    "uncached_input_tokens",
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_tokens",
    "cache_read_input_tokens",
    "total_input_tokens",
    "output_tokens",
    "cost_units_std",
    "cost_units_alt",
    "cost_units_cache_write",
    "visible_chatter_chars",
    "hidden_thinking_chars",
    "thinking_chars",
    "thinking_tokens",
    "visible_to_thinking_ratio",
    "skill_load_turns",
    "skill_load_calls",
    "distinct_skill_files",
    "distinct_ref_files",
    "retry_loop_events",
    "transport_retry_events",
    "logic_retry_events",
    "rollback_events",
    "tool_output_chars_total",
    "oversized_tool_outputs_gt4k",
    "transcript_wall_sec",
    "duration_api_ms",
    "local_gpu_sec",
)

COMPARE_BENCH_METRICS: tuple[tuple[str, str], ...] = (
    ("cost_units_std", "cost_units"),
    ("cost_units_alt", "cost_units"),
    ("cost_units_cache_write", "cost_units"),
    ("llm_turns", "turns"),
    ("tool_calls", "calls"),
    ("uncached_input_tokens", "tokens"),
    ("total_input_tokens", "tokens"),
    ("output_tokens", "tokens"),
    ("transcript_wall_sec", "seconds"),
    ("local_gpu_sec", "seconds"),
    ("thinking_tokens", "tokens"),
)


def _non_neg_int(value: Any) -> int:
    if type(value) is int and value >= 0:
        return value
    if type(value) is float and math.isfinite(value) and value >= 0 and value.is_integer():
        return int(value)
    return 0


def _non_neg_float(value: Any) -> float:
    if type(value) in (int, float) and math.isfinite(float(value)) and float(value) >= 0.0:
        return float(value)
    return 0.0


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


def _redact_path_for_report(raw: str) -> str:
    text = raw.strip().replace("\\", "/")
    text = REDACT_UNIX_HOME_RE.sub(r"\1<user>", text)
    text = REDACT_WIN_HOME_RE.sub(r"\1<user>", text)
    if len(text) > 160:
        return text[:157] + "..."
    return text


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
        for key in (
            "Path",
            "path",
            "TargetFile",
            "file_path",
            "notebook_path",
            "AbsolutePath",
            "filename",
            "file",
        ):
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


def _normalize_skill_token(token: str) -> str:
    cleaned = token.strip().strip("\"'(),:;<>")
    if "=" in cleaned and not cleaned.startswith(("/", "\\")) and not re.match(r"^[A-Za-z]:", cleaned):
        _, rhs = cleaned.split("=", 1)
        if rhs:
            cleaned = rhs.strip().strip("\"'(),:;<>")
    return cleaned.replace("\\", "/").lower()


def _extract_skill_targets(
    tool_name: str, args: dict[str, Any], fallback_text: str
) -> tuple[set[str], set[str]]:
    """Return (distinct_skill_keys, distinct_ref_keys) matched by a tool invocation."""
    lower_name = tool_name.lower()
    if lower_name in EDIT_TOOLS:
        return set(), set()

    skill_keys: set[str] = set()
    ref_keys: set[str] = set()

    # Claude Code native Skill tool invocation.
    if lower_name == "skill":
        sname = ""
        for key in ("skill", "name", "skill_name"):
            val = args.get(key)
            if isinstance(val, str) and val.strip():
                sname = val.strip().lower()
                break
        skill_keys.add(f"skill:{sname or 'unknown'}")
        return skill_keys, ref_keys

    candidates = _extract_strings(args)
    if not candidates and not lower_name and fallback_text:
        candidates = [fallback_text]

    is_file_tool = lower_name in FILE_ACCESS_TOOLS

    for raw_text in candidates:
        if not raw_text:
            continue
        if is_file_tool:
            whole = _normalize_skill_token(raw_text)
            if whole and not whole.endswith(".py") and SKILL_SCRIPT_EXCLUDE_RE.search(raw_text) is None:
                if SKILL_PATH_RE.search(raw_text) is not None:
                    if REF_PATH_RE.search(whole):
                        ref_keys.add(whole)
                    else:
                        skill_keys.add(whole)
                    continue
        for tok in PATH_TOKEN_RE.findall(raw_text):
            if SKILL_SCRIPT_EXCLUDE_RE.search(tok) is not None:
                continue
            norm = _normalize_skill_token(tok)
            if not norm or norm.endswith(".py"):
                continue
            if SKILL_PATH_RE.search(tok) is not None:
                if REF_PATH_RE.search(norm):
                    ref_keys.add(norm)
                else:
                    skill_keys.add(norm)

    return skill_keys, ref_keys


def _is_skill_load(tool_name: str, args: dict[str, Any], fallback_text: str) -> bool:
    skill_keys, ref_keys = _extract_skill_targets(tool_name, args, fallback_text)
    return bool(skill_keys or ref_keys)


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


def _extract_claude_content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                txt = item.get("text")
                if isinstance(txt, str):
                    parts.append(txt)
                elif isinstance(item.get("content"), str):
                    parts.append(item["content"])
        return "\n".join(parts)
    return ""


def _extract_usage_thinking_tokens(usage: Any) -> int:
    if not isinstance(usage, dict):
        return 0
    for key in ("thinking_tokens", "thinkingTokens", "reasoning_tokens", "reasoningTokens"):
        val = _non_neg_int(usage.get(key))
        if val > 0:
            return val
    details = usage.get("output_tokens_details") or usage.get("completion_tokens_details")
    if isinstance(details, dict):
        for key in ("reasoning_tokens", "thinking_tokens"):
            val = _non_neg_int(details.get(key))
            if val > 0:
                return val
    return 0


def _detect_transcript_format(path: Path) -> str:
    checked = 0
    with path.open("r", encoding="utf-8-sig", errors="replace") as stream:
        for raw_line in stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(entry, dict):
                continue
            checked += 1
            raw_type = entry.get("type")
            if isinstance(raw_type, str):
                if raw_type in CLAUDE_STREAM_EVENT_TYPES:
                    return "claude_stream_json"
                if raw_type.upper() in ANTIGRAVITY_EVENT_TYPES:
                    return "antigravity"
            if checked >= 100:
                break
    return "unknown"


class _ToolTracker:
    """Shared tool-call, skill-load, failure/retry, and rollback state machine."""

    def __init__(self) -> None:
        self.tool_calls_total = 0
        self.skill_load_calls = 0
        self.skill_load_turn_ids: set[int] = set()
        self.distinct_skill_keys: set[str] = set()
        self.distinct_ref_keys: set[str] = set()

        self.transport_retry_events = 0
        self.logic_retry_events = 0
        self.rollback_events = 0
        self.tool_output_chars_total = 0
        self.oversized_tool_outputs_gt4k = 0

        # Turn-boundary-aware failure & rollback state (never exported).
        self.current_turn_id: int | None = None
        self.last_cmd_failed = False
        self.last_cmd_failed_is_transport = False
        self.turn_cmd_failed = False
        self.turn_cmd_failed_is_transport = False
        self.turn_has_non_edit_success = False

        self.failed_sigs_since_edit: dict[tuple[str, str], bool] = {}
        self.edited_any_file = False
        self.saw_test_failure = False
        self.post_failure_rewrites: dict[str, int] = {}
        self.tripped_rewrite_files: set[str] = set()

    def _sync_turn(self, turn_id: int) -> None:
        if self.current_turn_id is not None and turn_id != self.current_turn_id:
            if self.turn_cmd_failed:
                self.last_cmd_failed = True
                self.last_cmd_failed_is_transport = self.turn_cmd_failed_is_transport
            elif self.turn_has_non_edit_success:
                self.last_cmd_failed = False
                self.last_cmd_failed_is_transport = False
            self.turn_cmd_failed = False
            self.turn_cmd_failed_is_transport = False
            self.turn_has_non_edit_success = False
        self.current_turn_id = turn_id

    def record_tool_output(self, output_text: str, *, is_truncated: bool = False) -> None:
        self.tool_output_chars_total += len(output_text)
        if len(output_text) > OVERSIZED_TOOL_OUTPUT_CHARS or is_truncated:
            self.oversized_tool_outputs_gt4k += 1

    def _record_retry(self, *, is_transport: bool) -> None:
        if is_transport:
            self.transport_retry_events += 1
        else:
            self.logic_retry_events += 1

    def process_tool_event(
        self,
        *,
        turn_id: int,
        tool_name: str,
        args: dict[str, Any],
        entry: dict[str, Any] | None,
        output_text: str,
        is_error: bool = False,
        extra_stderr: str = "",
    ) -> None:
        self._sync_turn(turn_id)

        lower_name = tool_name.lower()

        skill_keys, ref_keys = _extract_skill_targets(lower_name, args, output_text)
        if skill_keys or ref_keys:
            self.skill_load_calls += 1
            self.skill_load_turn_ids.add(turn_id)
            self.distinct_skill_keys.update(skill_keys)
            self.distinct_ref_keys.update(ref_keys)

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
        err_text = output_text
        if entry is not None and isinstance(entry.get("error"), str):
            err_text = err_text + "\n" + entry["error"]
        if extra_stderr:
            err_text = err_text + "\n" + extra_stderr

        is_transport_error = bool(COMMAND_FAILED_TO_RUN_RE.search(err_text)) or (
            is_command
            and (
                bool(BASE64_DECODE_ERROR_RE.search(err_text))
                or bool(SSH_TRANSPORT_ERROR_RE.search(err_text))
            )
        )

        failed = (
            is_error
            or status_str == "ERROR"
            or has_error_field
            or (is_command and exit_code is not None and exit_code != 0)
            or ("Encountered error in tool execution:" in err_text)
            or is_transport_error
        )

        if is_command and cmd_text and ROLLBACK_CMD_RE.search(cmd_text):
            self.rollback_events += 1

        if is_edit:
            fkey = _extract_file_key(args, entry)
            sig = (lower_name, _canonical_args_sig(args) or fkey)
            if failed:
                if sig[1] and sig in self.failed_sigs_since_edit:
                    self._record_retry(
                        is_transport=is_transport_error or self.failed_sigs_since_edit[sig]
                    )
                if sig[1]:
                    self.failed_sigs_since_edit[sig] = is_transport_error
            else:
                self.edited_any_file = True
                self.last_cmd_failed = False
                self.last_cmd_failed_is_transport = False
                self.turn_cmd_failed = False
                self.turn_cmd_failed_is_transport = False
                self.failed_sigs_since_edit.clear()
                if self.saw_test_failure and fkey:
                    count = self.post_failure_rewrites.get(fkey, 0) + 1
                    self.post_failure_rewrites[fkey] = count
                    if count >= 3 and fkey not in self.tripped_rewrite_files:
                        self.rollback_events += 1
                        self.tripped_rewrite_files.add(fkey)
            return

        if is_command:
            norm_cmd = " ".join(cmd_text.split())
            sig = (lower_name or "command", norm_cmd)
            is_test_like = bool(cmd_text and TEST_CMD_RE.search(cmd_text))
            if failed:
                sig_seen = bool(norm_cmd and sig in self.failed_sigs_since_edit)
                prior_failed = self.last_cmd_failed or self.turn_cmd_failed or sig_seen
                if prior_failed:
                    prior_is_transport = (
                        (self.turn_cmd_failed and self.turn_cmd_failed_is_transport)
                        or (self.last_cmd_failed and self.last_cmd_failed_is_transport)
                        or (sig_seen and self.failed_sigs_since_edit[sig])
                    )
                    self._record_retry(is_transport=is_transport_error or prior_is_transport)
                self.turn_cmd_failed = True
                self.turn_cmd_failed_is_transport = (
                    self.turn_cmd_failed_is_transport or is_transport_error
                )
                if norm_cmd:
                    self.failed_sigs_since_edit[sig] = (
                        self.failed_sigs_since_edit.get(sig, False) or is_transport_error
                    )
                if is_test_like or self.edited_any_file:
                    self.saw_test_failure = True
            else:
                # Preserve failed=True across parallel batch calls in the same turn;
                # only clear last_cmd_failed when the whole turn completes cleanly.
                self.turn_has_non_edit_success = True
                if is_test_like:
                    self.saw_test_failure = False
                    self.post_failure_rewrites.clear()
                    self.tripped_rewrite_files.clear()
            return

        # Other non-edit, non-command tool (read_file, grep_search, Read, Grep, etc.)
        args_sig = _canonical_args_sig(args)
        sig = (lower_name or "tool", args_sig)
        if failed:
            if args_sig and sig in self.failed_sigs_since_edit:
                self._record_retry(
                    is_transport=is_transport_error or self.failed_sigs_since_edit[sig]
                )
            if args_sig:
                self.failed_sigs_since_edit[sig] = (
                    self.failed_sigs_since_edit.get(sig, False) or is_transport_error
                )
        else:
            # Successful inspection breaks a consecutive-command streak across turns,
            # while preserving within-turn failure state and identical-sig memory until edit.
            self.turn_has_non_edit_success = True


def _finalize_metrics(
    *,
    transcript_format: str,
    llm_turns: int,
    num_turns: int,
    tracker: _ToolTracker,
    checkpoint_events: int,
    uncached_input_tokens: int,
    cache_creation_input_tokens: int,
    cache_read_tokens: int,
    output_tokens: int,
    visible_chatter_chars: int,
    hidden_thinking_chars: int,
    thinking_tokens: int,
    duration_api_ms: int,
    wall_sec: float | None,
    local_gpu_sec: float,
    malformed_lines: int,
    models_seen: set[str],
    model_usage: dict[str, dict[str, int | float]],
) -> dict[str, Any]:
    total_input_tokens = (
        uncached_input_tokens + cache_creation_input_tokens + cache_read_tokens
    )
    cost_units_std = round(
        COST_WEIGHTS_STD["uncached_input"]
        * (uncached_input_tokens + cache_creation_input_tokens)
        + COST_WEIGHTS_STD["cache_read"] * cache_read_tokens
        + COST_WEIGHTS_STD["output"] * output_tokens,
        4,
    )
    cost_units_alt = round(
        COST_WEIGHTS_ALT["uncached_input"]
        * (uncached_input_tokens + cache_creation_input_tokens)
        + COST_WEIGHTS_ALT["cache_read"] * cache_read_tokens
        + COST_WEIGHTS_ALT["output"] * output_tokens,
        4,
    )
    cost_units_cache_write = round(
        COST_WEIGHTS_CACHE_WRITE["cache_write"] * cache_creation_input_tokens
        + COST_WEIGHTS_CACHE_WRITE["uncached_input"] * uncached_input_tokens
        + COST_WEIGHTS_CACHE_WRITE["cache_read"] * cache_read_tokens
        + COST_WEIGHTS_CACHE_WRITE["output"] * output_tokens,
        4,
    )

    tools_per_turn = round(tracker.tool_calls_total / llm_turns, 4) if llm_turns > 0 else 0.0
    if hidden_thinking_chars > 0:
        visible_to_thinking_ratio: float | None = round(
            visible_chatter_chars / hidden_thinking_chars, 4
        )
    elif visible_chatter_chars == 0:
        visible_to_thinking_ratio = 0.0
    else:
        visible_to_thinking_ratio = None

    retry_loop_events = tracker.transport_retry_events + tracker.logic_retry_events

    return {
        "schema_version": SCHEMA_VERSION,
        "transcript_format": transcript_format,
        "llm_turns": llm_turns,
        "num_turns": num_turns,
        "tool_calls": tracker.tool_calls_total,
        "tools_per_turn": tools_per_turn,
        "checkpoint_events": checkpoint_events,
        "uncached_input_tokens": uncached_input_tokens,
        "input_tokens": uncached_input_tokens,
        "cache_creation_input_tokens": cache_creation_input_tokens,
        "cache_read_tokens": cache_read_tokens,
        "cache_read_input_tokens": cache_read_tokens,
        "total_input_tokens": total_input_tokens,
        "output_tokens": output_tokens,
        "cost_units_std": cost_units_std,
        "cost_units_alt": cost_units_alt,
        "cost_units_cache_write": cost_units_cache_write,
        "visible_chatter_chars": visible_chatter_chars,
        "hidden_thinking_chars": hidden_thinking_chars,
        "thinking_chars": hidden_thinking_chars,
        "thinking_tokens": thinking_tokens,
        "visible_to_thinking_ratio": visible_to_thinking_ratio,
        "skill_load_turns": len(tracker.skill_load_turn_ids),
        "skill_load_calls": tracker.skill_load_calls,
        "distinct_skill_files": len(tracker.distinct_skill_keys),
        "distinct_ref_files": len(tracker.distinct_ref_keys),
        "retry_loop_events": retry_loop_events,
        "transport_retry_events": tracker.transport_retry_events,
        "logic_retry_events": tracker.logic_retry_events,
        "rollback_events": tracker.rollback_events,
        "tool_output_chars_total": tracker.tool_output_chars_total,
        "oversized_tool_outputs_gt4k": tracker.oversized_tool_outputs_gt4k,
        "transcript_wall_sec": wall_sec,
        "duration_api_ms": duration_api_ms,
        "local_gpu_sec": local_gpu_sec,
        "malformed_lines": malformed_lines,
        "models": sorted(models_seen),
        "modelUsage": model_usage,
    }


def _extract_antigravity_metrics(path: Path, *, detected_format: str) -> dict[str, Any]:
    llm_turns = 0
    checkpoint_events = 0
    uncached_input_tokens = 0
    cache_creation_input_tokens = 0
    cache_read_tokens = 0
    output_tokens = 0
    visible_chatter_chars = 0
    hidden_thinking_chars = 0
    thinking_tokens = 0
    malformed_lines = 0

    models_seen: set[str] = set()
    timestamps: list[datetime] = []
    pending_calls: list[dict[str, Any]] = []
    tracker = _ToolTracker()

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
                while pending_calls:
                    leftover = pending_calls.pop(0)
                    tracker.process_tool_event(
                        turn_id=leftover["turn_id"],
                        tool_name=leftover["name"],
                        args=leftover["args"],
                        entry=None,
                        output_text="",
                    )

                llm_turns += 1
                uncached_input_tokens += _non_neg_int(entry.get("input_tokens"))
                cache_creation_input_tokens += _non_neg_int(
                    entry.get("cache_creation_input_tokens")
                )
                cache_read_tokens += _non_neg_int(
                    entry.get("cache_read_tokens")
                    if "cache_read_tokens" in entry
                    else entry.get("cache_read_input_tokens")
                )
                output_tokens += _non_neg_int(entry.get("output_tokens"))
                thinking_tokens += _non_neg_int(entry.get("thinking_tokens"))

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
                        tc_args = _coerce_args(
                            tc.get("args") if "args" in tc else tc.get("arguments")
                        )
                        tracker.tool_calls_total += 1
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
                truncated = entry.get("truncated_fields")
                is_truncated_content = isinstance(truncated, list) and "content" in truncated
                tracker.record_tool_output(output_text, is_truncated=is_truncated_content)

                explicit_name = str(
                    entry.get("tool_name") or entry.get("tool") or entry.get("name") or ""
                ).strip()
                explicit_args = _coerce_args(
                    entry.get("args")
                    if "args" in entry
                    else (
                        entry.get("arguments")
                        if "arguments" in entry
                        else entry.get("input")
                    )
                )

                if pending_calls:
                    paired = pending_calls.pop(0)
                    call_turn = paired["turn_id"]
                    call_name = explicit_name or paired["name"]
                    call_args = explicit_args or paired["args"]
                else:
                    tracker.tool_calls_total += 1
                    call_turn = llm_turns if llm_turns > 0 else 0
                    call_name = explicit_name
                    call_args = explicit_args

                tracker.process_tool_event(
                    turn_id=call_turn,
                    tool_name=call_name,
                    args=call_args,
                    entry=entry,
                    output_text=output_text,
                )
                continue

    while pending_calls:
        leftover = pending_calls.pop(0)
        tracker.process_tool_event(
            turn_id=leftover["turn_id"],
            tool_name=leftover["name"],
            args=leftover["args"],
            entry=None,
            output_text="",
        )

    if len(timestamps) >= 2:
        wall_sec: float | None = round((max(timestamps) - min(timestamps)).total_seconds(), 3)
    elif len(timestamps) == 1:
        wall_sec = 0.0
    else:
        wall_sec = None

    return _finalize_metrics(
        transcript_format=detected_format,
        llm_turns=llm_turns,
        num_turns=llm_turns,
        tracker=tracker,
        checkpoint_events=checkpoint_events,
        uncached_input_tokens=uncached_input_tokens,
        cache_creation_input_tokens=cache_creation_input_tokens,
        cache_read_tokens=cache_read_tokens,
        output_tokens=output_tokens,
        visible_chatter_chars=visible_chatter_chars,
        hidden_thinking_chars=hidden_thinking_chars,
        thinking_tokens=thinking_tokens,
        duration_api_ms=0,
        wall_sec=wall_sec,
        local_gpu_sec=0.0,
        malformed_lines=malformed_lines,
        models_seen=models_seen,
        model_usage={},
    )


def _sanitize_model_usage(raw_model_usage: Any) -> dict[str, dict[str, int | float]]:
    if not isinstance(raw_model_usage, dict):
        return {}
    sanitized: dict[str, dict[str, int | float]] = {}
    allowed_int_keys = (
        "inputTokens",
        "outputTokens",
        "cacheReadInputTokens",
        "cacheCreationInputTokens",
        "thinkingTokens",
        "webSearchRequests",
        "contextWindow",
        "maxOutputTokens",
    )
    allowed_float_keys = ("costUSD",)
    for raw_model, stats in raw_model_usage.items():
        m_clean = _sanitize_model_name(raw_model)
        if not m_clean or not isinstance(stats, dict):
            continue
        clean_stats: dict[str, int | float] = {}
        for k in allowed_int_keys:
            if k in stats:
                clean_stats[k] = _non_neg_int(stats.get(k))
        for k in allowed_float_keys:
            if k in stats:
                clean_stats[k] = round(_non_neg_float(stats.get(k)), 6)
        sanitized[m_clean] = clean_stats
    return sanitized


def _extract_claude_stream_metrics(path: Path) -> dict[str, Any]:
    llm_turns = 0
    result_num_turns = 0
    checkpoint_events = 0
    visible_chatter_chars = 0
    hidden_thinking_chars = 0
    malformed_lines = 0

    duration_api_ms = 0
    duration_ms = 0

    # Per-turn deduplicated usage from assistant messages (same message.id can span lines).
    msg_id_to_turn: dict[str, int] = {}
    usage_by_turn: dict[int, dict[str, int]] = {}
    seen_tool_use_ids: set[str] = set()
    seen_text_blocks: set[tuple[int, str, str]] = set()

    # Thinking tokens from distinct sources (reconciled without double-counting).
    system_thinking_tokens_sum = 0
    system_thinking_tokens_delta_sum = 0
    system_thinking_tokens_est_total = 0
    current_est_peak = 0
    system_thinking_tokens_max = 0
    block_thinking_tokens = 0
    result_thinking_tokens = 0

    result_usage: dict[str, int] | None = None
    model_usage: dict[str, dict[str, int | float]] = {}
    models_seen: set[str] = set()
    timestamps: list[datetime] = []

    pending_by_id: dict[str, dict[str, Any]] = {}
    pending_order: list[str] = []
    tracker = _ToolTracker()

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

            ts = _parse_iso_timestamp(entry.get("timestamp") or entry.get("created_at"))
            if ts is not None:
                timestamps.append(ts)

            etype = str(entry.get("type", "")).lower()

            if etype == "system":
                subtype = str(entry.get("subtype", "")).lower()
                if subtype == "init":
                    m_clean = _sanitize_model_name(entry.get("model"))
                    if m_clean:
                        models_seen.add(m_clean)
                elif subtype in {"compact_boundary", "checkpoint"}:
                    checkpoint_events += 1
                elif "thinking" in subtype:
                    # Handle Claude Code system/thinking_tokens events:
                    # real CLI emits estimated_tokens (per-turn running count) and
                    # estimated_tokens_delta (streaming increment); also support
                    # explicit thinking_tokens/tokens/count fields.
                    delta_val = _non_neg_int(entry.get("estimated_tokens_delta"))
                    if delta_val > 0:
                        system_thinking_tokens_delta_sum += delta_val

                    est_val = _non_neg_int(entry.get("estimated_tokens"))
                    if est_val > 0:
                        if est_val < current_est_peak:
                            system_thinking_tokens_est_total += current_est_peak
                            current_est_peak = est_val
                        else:
                            current_est_peak = max(current_est_peak, est_val)

                    tok_val = 0
                    for k in ("thinking_tokens", "tokens", "count", "thinkingTokens"):
                        v = _non_neg_int(entry.get(k))
                        if v > 0:
                            tok_val = v
                            break
                    if tok_val == 0 and isinstance(entry.get("data"), dict):
                        for k in ("thinking_tokens", "tokens", "count", "thinkingTokens"):
                            v = _non_neg_int(entry["data"].get(k))
                            if v > 0:
                                tok_val = v
                                break
                    if tok_val == 0:
                        tok_val = _extract_usage_thinking_tokens(entry.get("usage"))
                    cum_val = _non_neg_int(
                        entry.get("total_thinking_tokens")
                        or entry.get("cumulative_thinking_tokens")
                    )
                    if cum_val > 0:
                        system_thinking_tokens_max = max(system_thinking_tokens_max, cum_val)
                    if tok_val > 0:
                        if entry.get("cumulative") is True:
                            system_thinking_tokens_max = max(system_thinking_tokens_max, tok_val)
                        else:
                            system_thinking_tokens_sum += tok_val
                continue

            if etype == "assistant":
                if current_est_peak > 0:
                    system_thinking_tokens_est_total += current_est_peak
                    current_est_peak = 0
                msg = entry.get("message")
                if not isinstance(msg, dict):
                    msg = entry

                msg_id_raw = msg.get("id")
                msg_id = str(msg_id_raw).strip() if isinstance(msg_id_raw, str) and msg_id_raw.strip() else ""
                if msg_id:
                    if msg_id not in msg_id_to_turn:
                        llm_turns += 1
                        msg_id_to_turn[msg_id] = llm_turns
                    turn_id = msg_id_to_turn[msg_id]
                else:
                    llm_turns += 1
                    turn_id = llm_turns

                m_clean = _sanitize_model_name(msg.get("model") or entry.get("model"))
                if m_clean:
                    models_seen.add(m_clean)

                usage = msg.get("usage")
                if isinstance(usage, dict):
                    prev = usage_by_turn.setdefault(
                        turn_id,
                        {
                            "input_tokens": 0,
                            "cache_creation_input_tokens": 0,
                            "cache_read_input_tokens": 0,
                            "output_tokens": 0,
                            "thinking_tokens": 0,
                        },
                    )
                    prev["input_tokens"] = max(
                        prev["input_tokens"], _non_neg_int(usage.get("input_tokens"))
                    )
                    prev["cache_creation_input_tokens"] = max(
                        prev["cache_creation_input_tokens"],
                        _non_neg_int(usage.get("cache_creation_input_tokens")),
                    )
                    prev["cache_read_input_tokens"] = max(
                        prev["cache_read_input_tokens"],
                        _non_neg_int(
                            usage.get("cache_read_input_tokens")
                            if "cache_read_input_tokens" in usage
                            else usage.get("cache_read_tokens")
                        ),
                    )
                    prev["output_tokens"] = max(
                        prev["output_tokens"], _non_neg_int(usage.get("output_tokens"))
                    )
                    prev["thinking_tokens"] = max(
                        prev["thinking_tokens"], _extract_usage_thinking_tokens(usage)
                    )

                content_blocks = msg.get("content")
                if isinstance(content_blocks, list):
                    for block in content_blocks:
                        if not isinstance(block, dict):
                            continue
                        btype = str(block.get("type", "")).lower()
                        if btype == "thinking":
                            t_text = block.get("thinking")
                            if not isinstance(t_text, str):
                                t_text = block.get("text") if isinstance(block.get("text"), str) else ""
                            dedup_key = (turn_id, "thinking", t_text)
                            if t_text and dedup_key not in seen_text_blocks:
                                seen_text_blocks.add(dedup_key)
                                hidden_thinking_chars += len(t_text)
                            for tk in ("thinking_tokens", "tokens", "token_count"):
                                tv = _non_neg_int(block.get(tk))
                                if tv > 0:
                                    block_thinking_tokens += tv
                                    break
                        elif btype == "text":
                            txt = block.get("text")
                            if isinstance(txt, str) and txt:
                                dedup_key = (turn_id, "text", txt)
                                if dedup_key not in seen_text_blocks:
                                    seen_text_blocks.add(dedup_key)
                                    visible_chatter_chars += len(txt)
                        elif btype == "tool_use":
                            tc_id = str(block.get("id") or "").strip()
                            if tc_id and tc_id in seen_tool_use_ids:
                                continue
                            if tc_id:
                                seen_tool_use_ids.add(tc_id)
                            tc_name = str(block.get("name") or "").strip()
                            tc_args = _coerce_args(
                                block.get("input") if "input" in block else block.get("args")
                            )
                            tracker.tool_calls_total += 1
                            key = tc_id or f"anon_{tracker.tool_calls_total}"
                            pending_by_id[key] = {
                                "turn_id": turn_id,
                                "name": tc_name,
                                "args": tc_args,
                            }
                            pending_order.append(key)
                continue

            if etype == "user":
                msg = entry.get("message")
                if not isinstance(msg, dict):
                    continue
                content_blocks = msg.get("content")
                if not isinstance(content_blocks, list):
                    continue
                tur = entry.get("tool_use_result")
                tool_result_blocks = [
                    b
                    for b in content_blocks
                    if isinstance(b, dict) and str(b.get("type", "")).lower() == "tool_result"
                ]
                single_result = len(tool_result_blocks) == 1
                extra_stderr = (
                    tur["stderr"]
                    if single_result and isinstance(tur, dict) and isinstance(tur.get("stderr"), str)
                    else ""
                )

                for block in tool_result_blocks:
                    tc_id = str(block.get("tool_use_id") or "").strip()
                    is_err = bool(block.get("is_error"))
                    output_text = _extract_claude_content_text(block.get("content"))
                    tracker.record_tool_output(output_text, is_truncated=False)

                    paired: dict[str, Any] | None = None
                    if tc_id and tc_id in pending_by_id:
                        paired = pending_by_id.pop(tc_id)
                        if tc_id in pending_order:
                            pending_order.remove(tc_id)
                    elif pending_order:
                        first_key = pending_order.pop(0)
                        paired = pending_by_id.pop(first_key, None)

                    if paired is not None:
                        call_turn = paired["turn_id"]
                        call_name = paired["name"]
                        call_args = paired["args"]
                    else:
                        tracker.tool_calls_total += 1
                        call_turn = llm_turns if llm_turns > 0 else 0
                        call_name = ""
                        call_args = {}

                    synthetic_entry: dict[str, Any] = {
                        "status": "ERROR" if is_err else "DONE",
                    }
                    if is_err:
                        synthetic_entry["error"] = output_text
                    if single_result and isinstance(tur, dict):
                        for ec_key in ("exit_code", "exitCode", "returncode"):
                            if type(tur.get(ec_key)) is int:
                                synthetic_entry["exit_code"] = tur[ec_key]
                                break

                    tracker.process_tool_event(
                        turn_id=call_turn,
                        tool_name=call_name,
                        args=call_args,
                        entry=synthetic_entry,
                        output_text=output_text,
                        is_error=is_err,
                        extra_stderr=extra_stderr,
                    )
                continue

            if etype == "result":
                result_num_turns = max(result_num_turns, _non_neg_int(entry.get("num_turns")))
                duration_api_ms = max(duration_api_ms, _non_neg_int(entry.get("duration_api_ms")))
                duration_ms = max(duration_ms, _non_neg_int(entry.get("duration_ms")))

                ru = entry.get("usage")
                if isinstance(ru, dict):
                    result_usage = {
                        "input_tokens": _non_neg_int(ru.get("input_tokens")),
                        "cache_creation_input_tokens": _non_neg_int(
                            ru.get("cache_creation_input_tokens")
                        ),
                        "cache_read_input_tokens": _non_neg_int(
                            ru.get("cache_read_input_tokens")
                            if "cache_read_input_tokens" in ru
                            else ru.get("cache_read_tokens")
                        ),
                        "output_tokens": _non_neg_int(ru.get("output_tokens")),
                        "thinking_tokens": _extract_usage_thinking_tokens(ru),
                    }
                    result_thinking_tokens = max(
                        result_thinking_tokens, result_usage["thinking_tokens"]
                    )

                mu = _sanitize_model_usage(entry.get("modelUsage"))
                if mu:
                    model_usage = mu
                    models_seen.update(mu.keys())
                continue

    # Flush any trailing unpaired tool_use calls.
    for key in list(pending_order):
        leftover = pending_by_id.pop(key, None)
        if leftover is not None:
            tracker.process_tool_event(
                turn_id=leftover["turn_id"],
                tool_name=leftover["name"],
                args=leftover["args"],
                entry=None,
                output_text="",
            )

    # Reconcile token totals from result.usage, modelUsage, and per-turn assistant usage.
    turn_in = sum(u["input_tokens"] for u in usage_by_turn.values())
    turn_cc = sum(u["cache_creation_input_tokens"] for u in usage_by_turn.values())
    turn_cr = sum(u["cache_read_input_tokens"] for u in usage_by_turn.values())
    turn_out = sum(u["output_tokens"] for u in usage_by_turn.values())
    turn_think = sum(u["thinking_tokens"] for u in usage_by_turn.values())

    mu_in = sum(_non_neg_int(v.get("inputTokens")) for v in model_usage.values())
    mu_cc = sum(_non_neg_int(v.get("cacheCreationInputTokens")) for v in model_usage.values())
    mu_cr = sum(_non_neg_int(v.get("cacheReadInputTokens")) for v in model_usage.values())
    mu_out = sum(_non_neg_int(v.get("outputTokens")) for v in model_usage.values())
    mu_think = sum(_non_neg_int(v.get("thinkingTokens")) for v in model_usage.values())

    if result_usage is not None and any(
        result_usage[k] > 0
        for k in (
            "input_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
            "output_tokens",
        )
    ):
        uncached_input_tokens = result_usage["input_tokens"]
        cache_creation_input_tokens = result_usage["cache_creation_input_tokens"]
        cache_read_tokens = result_usage["cache_read_input_tokens"]
        output_tokens = result_usage["output_tokens"]
    elif any(v > 0 for v in (mu_in, mu_cc, mu_cr, mu_out)):
        uncached_input_tokens = mu_in
        cache_creation_input_tokens = mu_cc
        cache_read_tokens = mu_cr
        output_tokens = mu_out
    else:
        uncached_input_tokens = turn_in
        cache_creation_input_tokens = turn_cc
        cache_read_tokens = turn_cr
        output_tokens = turn_out

    if current_est_peak > 0:
        system_thinking_tokens_est_total += current_est_peak
        current_est_peak = 0

    thinking_tokens = max(
        system_thinking_tokens_delta_sum,
        system_thinking_tokens_est_total,
        system_thinking_tokens_sum,
        system_thinking_tokens_max,
        block_thinking_tokens,
        turn_think,
        result_thinking_tokens,
        mu_think,
    )

    effective_turns = llm_turns if llm_turns > 0 else result_num_turns
    num_turns = result_num_turns if result_num_turns > 0 else effective_turns

    if duration_ms > 0:
        wall_sec: float | None = round(duration_ms / 1000.0, 3)
    elif duration_api_ms > 0:
        wall_sec = round(duration_api_ms / 1000.0, 3)
    elif len(timestamps) >= 2:
        wall_sec = round((max(timestamps) - min(timestamps)).total_seconds(), 3)
    elif len(timestamps) == 1:
        wall_sec = 0.0
    else:
        wall_sec = None

    local_gpu_sec = round(duration_api_ms / 1000.0, 3) if duration_api_ms > 0 else 0.0

    return _finalize_metrics(
        transcript_format="claude_stream_json",
        llm_turns=effective_turns,
        num_turns=num_turns,
        tracker=tracker,
        checkpoint_events=checkpoint_events,
        uncached_input_tokens=uncached_input_tokens,
        cache_creation_input_tokens=cache_creation_input_tokens,
        cache_read_tokens=cache_read_tokens,
        output_tokens=output_tokens,
        visible_chatter_chars=visible_chatter_chars,
        hidden_thinking_chars=hidden_thinking_chars,
        thinking_tokens=thinking_tokens,
        duration_api_ms=duration_api_ms,
        wall_sec=wall_sec,
        local_gpu_sec=local_gpu_sec,
        malformed_lines=malformed_lines,
        models_seen=models_seen,
        model_usage=model_usage,
    )


def extract_transcript_metrics(transcript_path: Path | str) -> dict[str, Any]:
    """Auto-detect format and parse a single transcript JSONL file into anonymized metrics."""
    path = Path(transcript_path)
    detected = _detect_transcript_format(path)
    if detected == "claude_stream_json":
        return _extract_claude_stream_metrics(path)
    return _extract_antigravity_metrics(path, detected_format=detected)


def _is_baseline_arm(arm: str) -> bool:
    cleaned = arm.strip().lower()
    if not cleaned:
        return False
    if cleaned in BASELINE_ARM_NAMES:
        return True
    return cleaned.startswith(("baseline", "clean_baseline", "no_skill"))


def check_skill_injection(
    transcript_or_metrics: Path | str | dict[str, Any],
    *,
    arm: str = "",
    is_baseline: bool | None = None,
    expect_skill_load: bool | None = None,
) -> dict[str, Any]:
    """Validate skill read trace presence for non-baseline arms and zero loads for clean baseline."""
    if isinstance(transcript_or_metrics, dict):
        metrics = transcript_or_metrics
    else:
        metrics = extract_transcript_metrics(transcript_or_metrics)

    if expect_skill_load is not None:
        expected = bool(expect_skill_load)
    elif is_baseline is not None:
        expected = not bool(is_baseline)
    elif arm:
        expected = not _is_baseline_arm(arm)
    else:
        expected = True

    skill_load_calls = _non_neg_int(metrics.get("skill_load_calls"))
    skill_load_turns = _non_neg_int(metrics.get("skill_load_turns"))
    distinct_skill_files = _non_neg_int(metrics.get("distinct_skill_files"))
    distinct_ref_files = _non_neg_int(metrics.get("distinct_ref_files"))

    violations: list[str] = []
    if expected:
        if skill_load_calls <= 0:
            violations.append("missing_skill_read_trace")
    else:
        if skill_load_calls > 0 or distinct_skill_files > 0 or distinct_ref_files > 0:
            violations.append("baseline_unexpected_skill_load")

    return {
        "passed": len(violations) == 0,
        "arm": arm,
        "expect_skill_load": expected,
        "skill_load_calls": skill_load_calls,
        "skill_load_turns": skill_load_turns,
        "distinct_skill_files": distinct_skill_files,
        "distinct_ref_files": distinct_ref_files,
        "violations": violations,
    }


def _normalize_root_prefixes(roots: Sequence[Path | str] | None) -> list[str]:
    if not roots:
        return []
    prefixes: list[str] = []
    seen: set[str] = set()
    for raw in roots:
        text = str(raw).strip().replace("\\", "/").rstrip("/")
        if not text:
            continue
        variants = [text]
        low = text.lower()
        if low == "/tmp" or low.startswith("/tmp/"):
            variants.append("/private" + text)
        elif low == "/private/tmp" or low.startswith("/private/tmp/"):
            variants.append(text[len("/private") :])
        elif low == "/var" or low.startswith("/var/"):
            variants.append("/private" + text)
        elif low == "/private/var" or low.startswith("/private/var/"):
            variants.append(text[len("/private") :])
        for v in variants:
            norm = v.lower()
            if norm not in seen:
                seen.add(norm)
                prefixes.append(norm)
    return prefixes


def _path_matches_prefixes(norm_path: str, prefixes: list[str]) -> bool:
    for pref in prefixes:
        if norm_path == pref or norm_path.startswith(pref + "/"):
            return True
    return False


def _is_absolute_path_str(text: str) -> bool:
    if not text:
        return False
    return (
        text.startswith("/")
        or text.startswith("~/")
        or text.startswith("~\\")
        or bool(re.match(r"^[A-Za-z]:[/\\]", text))
    )


def _iter_transcript_audit_events(path: Path, fmt: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (tool_invocations, init_events) for isolation auditing."""
    tool_events: list[dict[str, Any]] = []
    init_events: list[dict[str, Any]] = []

    with path.open("r", encoding="utf-8-sig", errors="replace") as stream:
        for raw_line in stream:
            line = raw_line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(entry, dict):
                continue

            if fmt == "claude_stream_json":
                etype = str(entry.get("type", "")).lower()
                if etype == "system" and str(entry.get("subtype", "")).lower() == "init":
                    init_events.append(entry)
                elif etype == "assistant":
                    msg = entry.get("message")
                    if not isinstance(msg, dict):
                        msg = entry
                    blocks = msg.get("content")
                    if isinstance(blocks, list):
                        for block in blocks:
                            if isinstance(block, dict) and str(block.get("type", "")).lower() == "tool_use":
                                tool_events.append(
                                    {
                                        "tool": str(block.get("name") or "").strip(),
                                        "args": _coerce_args(
                                            block.get("input") if "input" in block else block.get("args")
                                        ),
                                    }
                                )
            else:
                etype = str(entry.get("type", "")).upper()
                if etype == "PLANNER_RESPONSE":
                    raw_tcs = entry.get("tool_calls")
                    if isinstance(raw_tcs, list):
                        for tc in raw_tcs:
                            if isinstance(tc, dict):
                                tool_events.append(
                                    {
                                        "tool": str(tc.get("name") or tc.get("tool") or "").strip(),
                                        "args": _coerce_args(
                                            tc.get("args") if "args" in tc else tc.get("arguments")
                                        ),
                                    }
                                )
                elif etype == "GENERIC":
                    explicit_name = str(
                        entry.get("tool_name") or entry.get("tool") or entry.get("name") or ""
                    ).strip()
                    explicit_args = _coerce_args(
                        entry.get("args")
                        if "args" in entry
                        else (
                            entry.get("arguments")
                            if "arguments" in entry
                            else entry.get("input")
                        )
                    )
                    if explicit_name or explicit_args:
                        tool_events.append({"tool": explicit_name, "args": explicit_args})

    return tool_events, init_events


def audit_isolation(
    transcript_path: Path | str,
    *,
    allowed_roots: Sequence[Path | str] | None = None,
    forbidden_roots: Sequence[Path | str] | None = None,
    cell_id: str | None = None,
    arm: str = "",
    is_baseline: bool | None = None,
    expect_skill_load: bool | None = None,
    allow_global_claude: bool = False,
) -> dict[str, Any]:
    """Audit a transcript for skill-injection compliance, global ~/.claude leaks,
    cross-cell / forbidden path accesses, and unexpected MCP servers.

    Never returns raw usernames or unredacted local home paths.
    """
    path = Path(transcript_path)
    metrics = extract_transcript_metrics(path)
    fmt = str(metrics.get("transcript_format", "unknown"))

    allowed_prefixes = _normalize_root_prefixes(allowed_roots)
    forbidden_prefixes = _normalize_root_prefixes(forbidden_roots)

    tool_events, init_events = _iter_transcript_audit_events(path, fmt)

    violations: list[dict[str, Any]] = []
    global_claude_leaks = 0
    cross_cell_leaks = 0
    forbidden_path_leaks = 0
    unexpected_mcp_servers = 0

    seen_violation_keys: set[tuple[str, str, str]] = set()

    def add_violation(kind: str, tool: str, target: str) -> None:
        redacted = _redact_path_for_report(target)
        key = (kind, tool, redacted)
        if key in seen_violation_keys:
            return
        seen_violation_keys.add(key)
        violations.append({"kind": kind, "tool": tool, "target": redacted})

    # 1. Inspect Claude Code system/init metadata for global ~/.claude and MCP leaks.
    init_cwd = ""
    for init_ev in init_events:
        if not init_cwd and isinstance(init_ev.get("cwd"), str) and init_ev["cwd"].strip():
            init_cwd = init_ev["cwd"].strip().replace("\\", "/")
        mcp_servers = init_ev.get("mcp_servers")
        if isinstance(mcp_servers, list) and len(mcp_servers) > 0:
            unexpected_mcp_servers += len(mcp_servers)
            for srv in mcp_servers:
                srv_name = (
                    str(srv.get("name") or "mcp")
                    if isinstance(srv, dict)
                    else str(srv)
                )
                add_violation("unexpected_mcp_server", "system/init", srv_name)

        if not allow_global_claude:
            for field in ("memory_paths", "plugins", "skills"):
                for text in _extract_strings(init_ev.get(field)):
                    if GLOBAL_CLAUDE_PATH_RE.search(text):
                        norm = text.strip().replace("\\", "/").lower()
                        if not (allowed_prefixes and _path_matches_prefixes(norm, allowed_prefixes)):
                            global_claude_leaks += 1
                            add_violation("global_claude_leak", f"system/init:{field}", text)

    # 2. Inspect every tool invocation for global ~/.claude, forbidden, and cross-cell paths.
    cell_sibling_re: re.Pattern[str] | None = None
    if cell_id and cell_id.strip():
        escaped_cid = re.escape(cell_id.strip().lower())
        cell_sibling_re = re.compile(rf"/(?:cell|run)[-_](?!{escaped_cid}\b)[a-z0-9._-]+(?:/|$)")

    for ev in tool_events:
        tool_name = str(ev.get("tool") or "")
        lower_tool = tool_name.lower()
        args = ev.get("args") if isinstance(ev.get("args"), dict) else {}
        strings = _extract_strings(args)

        is_cmd = lower_tool in COMMAND_TOOLS
        is_file_tool = lower_tool in FILE_ACCESS_TOOLS

        # Collect candidate path strings for scope verification.
        candidate_paths: list[str] = []
        if is_file_tool:
            for key in (
                "Path",
                "path",
                "TargetFile",
                "file_path",
                "notebook_path",
                "AbsolutePath",
                "filename",
                "file",
                "SearchPath",
                "DirectoryPath",
                "SearchDirectory",
            ):
                val = args.get(key)
                if isinstance(val, str) and val.strip():
                    candidate_paths.append(val.strip())
        elif is_cmd:
            cmd_text = _extract_command_text(args)
            if cmd_text:
                for match in ABS_PATH_IN_CMD_RE.finditer(cmd_text):
                    candidate_paths.append(match.group(1).strip().strip("\"'(),:;"))
        else:
            for s in strings:
                if _is_absolute_path_str(s.strip()):
                    candidate_paths.append(s.strip())

        # Global ~/.claude scan across ALL argument strings.
        if not allow_global_claude:
            for s in strings:
                for m in GLOBAL_CLAUDE_PATH_RE.finditer(s):
                    hit = m.group(0).strip().strip("\"'=:(;,")
                    norm_hit = hit.replace("\\", "/").lower()
                    if allowed_prefixes and _path_matches_prefixes(norm_hit, allowed_prefixes):
                        continue
                    global_claude_leaks += 1
                    add_violation("global_claude_leak", tool_name or "tool", hit)

        # Forbidden root & allowed root / cross-cell scan across candidate paths.
        for raw_p in candidate_paths:
            norm_raw = raw_p.replace("\\", "/")
            if init_cwd and not _is_absolute_path_str(raw_p) and ".." in norm_raw.split("/"):
                norm_raw = posixpath.normpath(posixpath.join(init_cwd, norm_raw))
            elif norm_raw.startswith("/") and ".." in norm_raw.split("/"):
                norm_raw = posixpath.normpath(norm_raw)
            norm_p = norm_raw.rstrip("/").lower()
            if not norm_p:
                continue

            if forbidden_prefixes and _path_matches_prefixes(norm_p, forbidden_prefixes):
                forbidden_path_leaks += 1
                add_violation("forbidden_path_access", tool_name or "tool", norm_raw)
                continue

            if cell_sibling_re is not None and cell_sibling_re.search(norm_p):
                if not (allowed_prefixes and _path_matches_prefixes(norm_p, allowed_prefixes)):
                    cross_cell_leaks += 1
                    add_violation("cross_cell_path_leak", tool_name or "tool", norm_raw)
                    continue

            if allowed_prefixes and _is_absolute_path_str(norm_raw):
                if _path_matches_prefixes(norm_p, allowed_prefixes):
                    continue
                if is_cmd and any(
                    norm_p == pref.rstrip("/") or norm_p.startswith(pref)
                    for pref in BENIGN_CMD_ABS_PREFIXES
                ):
                    continue
                cross_cell_leaks += 1
                add_violation("out_of_scope_path_access", tool_name or "tool", norm_raw)

    # 3. Skill injection check (when caller specifies arm / baseline / expectation).
    skill_injection: dict[str, Any] | None = None
    if arm or is_baseline is not None or expect_skill_load is not None:
        skill_injection = check_skill_injection(
            metrics,
            arm=arm,
            is_baseline=is_baseline,
            expect_skill_load=expect_skill_load,
        )
        for v_code in skill_injection["violations"]:
            add_violation(v_code, "skill_injection", arm or "unspecified")

    return {
        "passed": len(violations) == 0,
        "transcript_format": fmt,
        "global_claude_leaks": global_claude_leaks,
        "cross_cell_leaks": cross_cell_leaks,
        "forbidden_path_leaks": forbidden_path_leaks,
        "unexpected_mcp_servers": unexpected_mcp_servers,
        "skill_injection": skill_injection,
        "violation_count": len(violations),
        "violations": violations,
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
            raise ValueError(
                "Batch manifest object must contain a list under 'runs', 'entries', or 'transcripts'"
            )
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
        f"Transcript telemetry (schema v{metrics['schema_version']}, format={metrics['transcript_format']}):",
        f"  turns={metrics['llm_turns']} (num_turns={metrics['num_turns']}) "
        f"tool_calls={metrics['tool_calls']} tools/turn={metrics['tools_per_turn']} "
        f"checkpoints={metrics['checkpoint_events']}",
        f"  tokens: uncached_in={metrics['uncached_input_tokens']} "
        f"cache_write={metrics['cache_creation_input_tokens']} "
        f"cache_read={metrics['cache_read_tokens']} total_in={metrics['total_input_tokens']} "
        f"out={metrics['output_tokens']} thinking_tok={metrics['thinking_tokens']}",
        f"  cost_units: std={metrics['cost_units_std']} "
        f"cache_write={metrics['cost_units_cache_write']} alt={metrics['cost_units_alt']}",
        f"  chatter: visible_chars={metrics['visible_chatter_chars']} "
        f"thinking_chars={metrics['hidden_thinking_chars']} "
        f"ratio={metrics['visible_to_thinking_ratio']}",
        f"  skills: load_turns={metrics['skill_load_turns']} load_calls={metrics['skill_load_calls']} "
        f"distinct_skills={metrics['distinct_skill_files']} distinct_refs={metrics['distinct_ref_files']}",
        f"  friction: retry_loops={metrics['retry_loop_events']} "
        f"(transport={metrics['transport_retry_events']} logic={metrics['logic_retry_events']}) "
        f"rollbacks={metrics['rollback_events']}",
        f"  tool_outputs: total_chars={metrics['tool_output_chars_total']} "
        f"oversized_gt4k={metrics['oversized_tool_outputs_gt4k']}",
        f"  wall_sec={metrics['transcript_wall_sec']} local_gpu_sec={metrics['local_gpu_sec']} "
        f"duration_api_ms={metrics['duration_api_ms']} malformed_lines={metrics['malformed_lines']}",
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
            f"med_cost_cw={arm_m['cost_units_cache_write']['median']} "
            f"med_turns={arm_m['llm_turns']['median']} "
            f"retries={arm_m['retry_loop_events']['sum']} "
            f"rollbacks={arm_m['rollback_events']['sum']}"
        )
    if report["emitted_compare_files"]:
        lines.append(f"  emitted compare_bench files: {len(report['emitted_compare_files'])}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract anonymized real-activity harness telemetry from transcript JSONL files"
    )
    parser.add_argument("transcript", nargs="?", type=Path, help="Path to a single transcript JSONL file")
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
    parser.add_argument("--audit-isolation", action="store_true", help="Run isolation & skill-injection audit on single transcript")
    parser.add_argument("--arm", type=str, default="", help="Arm label for --audit-isolation")
    parser.add_argument("--allowed-root", action="append", dest="allowed_roots", help="Allowed root path for --audit-isolation")
    parser.add_argument("--forbidden-root", action="append", dest="forbidden_roots", help="Forbidden root path for --audit-isolation")
    parser.add_argument("--cell-id", type=str, default=None, help="Cell ID for cross-cell leak detection in --audit-isolation")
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
            if args.audit_isolation:
                audit = audit_isolation(
                    args.transcript,
                    allowed_roots=args.allowed_roots,
                    forbidden_roots=args.forbidden_roots,
                    cell_id=args.cell_id,
                    arm=args.arm,
                )
                payload: dict[str, Any] = {"metrics": metrics, "isolation_audit": audit}
                if args.json:
                    print(json.dumps(payload, indent=2, allow_nan=False))
                else:
                    print(_format_single_text(metrics))
                    print(
                        f"  isolation_audit: passed={audit['passed']} "
                        f"violations={audit['violation_count']}"
                    )
                return 0 if audit["passed"] else 1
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
