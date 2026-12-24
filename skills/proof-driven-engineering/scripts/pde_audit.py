#!/usr/bin/env python3
"""Deterministic audit packet planner, fail-closed verification gate, and ledger.

Zero-dependency Python 3.11+ stdlib sidecar for Proof-Driven Engineering (PDE).
MIT License.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import os
import re
import stat
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


EXIT_CLEAN = 0
EXIT_BLOCKING_FINDINGS = 1
EXIT_MALFORMED = 2
EXIT_VERIFIER_REQUIRED = 3
EXIT_INCOMPLETE_COVERAGE = 4

VALID_VERDICTS = ("confirmed", "primitive", "refuted", "not-applicable", "unclear")
VALID_SEVERITIES = ("critical", "high", "medium", "low", "info")
VALID_CONFIDENCE_LABELS = ("high", "medium", "low")
REQUIRED_FINDING_FIELDS = (
    "id",
    "title",
    "file",
    "line",
    "controller",
    "before",
    "gain",
    "blast_radius",
    "counterevidence",
    "proof_gaps",
    "verdict",
    "confidence",
)
INCOMPLETE_STATUSES = frozenset({
    "blocked",
    "skipped",
    "untested",
    "stopped",
    "canceled",
    "cancelled",
    "budget_capped",
    "truncated",
    "timeout",
    "partial",
    "incomplete",
    "error",
    "failed",
})
COMPLETE_RUN_STATUSES = frozenset({"complete", "completed", "ok", "done", "finished"})

SKIP_DIRS = frozenset({
    ".git",
    "node_modules",
    "vendor",
    "third_party",
    "dist",
    "build",
    "target",
    "__pycache__",
    ".venv",
    "venv",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
})
SKIP_FILES = frozenset({
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "Cargo.lock",
    "poetry.lock",
    "uv.lock",
    "go.sum",
})
SKIP_SUFFIXES = (".pyc", ".pyo", ".so", ".dll", ".dylib", ".exe", ".min.js", ".min.css", ".map")

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_NON_PY_DEF_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:export\s+)?(?:fn|func|function)\s+([A-Za-z_][A-Za-z0-9_]*)\b"
)


class SourceMutatedError(RuntimeError):
    """Raised when repository source state diverges from expected snapshot."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        out[key] = value
    return out


def _reject_constant(value: str) -> None:
    raise ValueError(f"Nonstandard JSON constant rejected: {value!r}")


def _load_json_strict(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as stream:
        return json.load(stream, object_pairs_hook=_unique_object, parse_constant=_reject_constant)


def _safe_read_regular(path: Path, root: Path) -> bytes:
    root_res = root.resolve(strict=True)
    lst = os.lstat(path)
    if stat.S_ISLNK(lst.st_mode):
        raise ValueError(f"ERROR: symlink refused in snapshot/plan: {path}")
    if not stat.S_ISREG(lst.st_mode):
        raise ValueError(f"ERROR: non-regular file refused: {path}")
    res = path.resolve(strict=True)
    if not res.is_relative_to(root_res):
        raise ValueError(f"ERROR: path escapes root: {path}")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(str(path), flags)
    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode):
            raise ValueError(f"ERROR: opened descriptor is not regular: {path}")
    except BaseException:
        os.close(fd)
        raise
    with os.fdopen(fd, "rb") as stream:
        return stream.read()


def _git_blob_sha1(data: bytes) -> str:
    header = f"blob {len(data)}\x00".encode("ascii")
    return hashlib.sha1(header + data).hexdigest()


def compute_source_snapshot(root: Path | str) -> dict[str, Any]:
    """Compute deterministic per-file SHA-256 + git-blob keys and root snapshot_sha256."""
    root_res = Path(root).resolve(strict=True)
    if not root_res.is_dir():
        raise ValueError(f"ERROR: root is not a directory: {root}")

    files: dict[str, dict[str, Any]] = {}
    stack: list[Path] = [root_res]
    while stack:
        current = stack.pop()
        entries = sorted(os.scandir(current), key=lambda e: e.name)
        dirs: list[Path] = []
        for entry in entries:
            full = Path(entry.path)
            lst = os.lstat(full)
            if stat.S_ISLNK(lst.st_mode):
                continue
            if stat.S_ISDIR(lst.st_mode):
                if entry.name in SKIP_DIRS:
                    continue
                dirs.append(full)
                continue
            if not stat.S_ISREG(lst.st_mode):
                continue
            if entry.name in SKIP_FILES or any(entry.name.lower().endswith(s) for s in SKIP_SUFFIXES):
                continue
            rel = full.relative_to(root_res).as_posix()
            data = _safe_read_regular(full, root_res)
            files[rel] = {
                "sha256": hashlib.sha256(data).hexdigest(),
                "git_blob_sha1": _git_blob_sha1(data),
                "bytes": len(data),
            }
        for d in reversed(dirs):
            stack.append(d)

    ordered_files = {k: files[k] for k in sorted(files)}
    snap_hash = hashlib.sha256()
    for rel, meta in ordered_files.items():
        snap_hash.update(f"{rel}\x00{meta['sha256']}\n".encode("utf-8"))

    return {
        "snapshot_sha256": snap_hash.hexdigest(),
        "file_count": len(ordered_files),
        "files": ordered_files,
    }


def assert_source_unchanged(
    root: Path | str,
    expected_snapshot: str,
    *,
    baseline_files: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verify source files under root match expected_snapshot; raise SourceMutatedError on drift."""
    if not isinstance(expected_snapshot, str) or not _SHA256_RE.match(expected_snapshot):
        raise ValueError(f"ERROR: expected_snapshot must be 64-char lowercase hex SHA-256, got {expected_snapshot!r}")
    current = compute_source_snapshot(root)
    if current["snapshot_sha256"] != expected_snapshot:
        changed: list[str] = []
        if isinstance(baseline_files, dict):
            old_map = {
                k: (v["sha256"] if isinstance(v, dict) else str(v))
                for k, v in baseline_files.items()
            }
            cur_map = {k: v["sha256"] for k, v in current["files"].items()}
            for k in sorted(set(old_map) | set(cur_map)):
                if old_map.get(k) != cur_map.get(k):
                    changed.append(k)
        detail = f" (changed files: {', '.join(changed[:10])})" if changed else ""
        raise SourceMutatedError(
            f"ERROR: source mutated during audit: expected snapshot {expected_snapshot[:12]}..., "
            f"actual {current['snapshot_sha256'][:12]}...{detail}"
        )
    return current


def compute_instruction_digests(skills_dir: Path | str | None) -> tuple[dict[str, str], str | None]:
    """Compute SHA-256 digests over all .md instruction files in skills_dir."""
    if skills_dir is None:
        return {}, None
    root = Path(skills_dir).resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"ERROR: skills-dir is not a directory: {skills_dir}")
    digests: dict[str, str] = {}
    for md in sorted(root.rglob("*.md")):
        if md.is_symlink() or not md.is_file():
            continue
        rel = md.relative_to(root).as_posix()
        data = _safe_read_regular(md, root)
        digests[rel] = hashlib.sha256(data).hexdigest()
    bundle = hashlib.sha256()
    for rel, sha in digests.items():
        bundle.update(f"{rel}\x00{sha}\n".encode("utf-8"))
    return digests, bundle.hexdigest()


def _extract_file_dependencies(root: Path, rel_paths: list[str]) -> dict[str, set[str]]:
    """Build lightweight map: defined_file -> set of files that import or call its symbols."""
    root_res = root.resolve(strict=True)
    symbols_by_file: dict[str, set[str]] = {}
    module_to_file: dict[str, str] = {}
    texts: dict[str, str] = {}

    for rel in rel_paths:
        p = PurePosixPath(rel)
        if p.suffix.lower() == ".py":
            mod = rel[:-3].replace("/", ".")
            if mod.endswith(".__init__"):
                mod = mod[:-9]
            module_to_file[mod] = rel
            module_to_file[p.stem] = rel
        try:
            text = _safe_read_regular(root_res / rel, root_res).decode("utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        texts[rel] = text
        defs: set[str] = set()
        if p.suffix.lower() == ".py":
            try:
                tree = ast.parse(text)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        if not node.name.startswith("_") and len(node.name) >= 3:
                            defs.add(node.name)
            except SyntaxError:
                pass
        elif p.suffix.lower() in (".rs", ".go", ".js", ".ts", ".mjs", ".cjs", ".jsx", ".tsx"):
            for line in text.splitlines():
                m = _NON_PY_DEF_RE.match(line)
                if m and len(m.group(1)) >= 3:
                    defs.add(m.group(1))
        if defs:
            symbols_by_file[rel] = defs

    symbol_owners: dict[str, set[str]] = {}
    for rel, defs in symbols_by_file.items():
        for sym in defs:
            symbol_owners.setdefault(sym, set()).add(rel)

    dependents: dict[str, set[str]] = {rel: set() for rel in rel_paths}
    all_syms = sorted(symbol_owners)
    call_re = re.compile(r"\b(" + "|".join(re.escape(s) for s in all_syms) + r")\s*\(") if all_syms else None

    for rel, text in texts.items():
        if rel.endswith(".py"):
            try:
                tree = ast.parse(text)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            target = module_to_file.get(alias.name) or module_to_file.get(alias.name.split(".")[-1])
                            if target and target != rel:
                                dependents[target].add(rel)
                    elif isinstance(node, ast.ImportFrom):
                        if node.module:
                            target = module_to_file.get(node.module) or module_to_file.get(node.module.split(".")[-1])
                            if target and target != rel:
                                dependents[target].add(rel)
                        for alias in node.names:
                            target = module_to_file.get(alias.name)
                            if target and target != rel:
                                dependents[target].add(rel)
                    elif isinstance(node, ast.Call):
                        name = node.func.id if isinstance(node.func, ast.Name) else (
                            node.func.attr if isinstance(node.func, ast.Attribute) else None
                        )
                        if name and name in symbol_owners:
                            for owner in symbol_owners[name]:
                                if owner != rel:
                                    dependents[owner].add(rel)
            except SyntaxError:
                pass
        elif call_re is not None:
            for m in call_re.finditer(text):
                for owner in symbol_owners.get(m.group(1), ()):
                    if owner != rel:
                        dependents[owner].add(rel)
    return dependents


def _partition_units(file_list: list[str], unit_size: int) -> list[dict[str, Any]]:
    if unit_size < 1:
        raise ValueError("ERROR: --unit-size must be >= 1")
    if not file_list:
        return []
    # Sort by parent directory then filename so sibling modules land in the same packet.
    ordered = sorted(file_list, key=lambda p: (str(PurePosixPath(p).parent), PurePosixPath(p).name))
    units: list[dict[str, Any]] = []
    for idx in range(0, len(ordered), unit_size):
        chunk = ordered[idx : idx + unit_size]
        units.append({
            "unit_id": f"unit-{len(units) + 1:03d}",
            "file_count": len(chunk),
            "files": chunk,
        })
    return units


def plan_units(
    root: Path | str,
    *,
    unit_size: int = 12,
    skills_dir: Path | str | None = None,
    baseline_path: Path | str | None = None,
    stale_only: bool = False,
    model: str | None = None,
    effort: str | None = None,
) -> dict[str, Any]:
    """Partition repo files deterministically into ~unit_size packets with stale-only carry-forward."""
    root_res = Path(root).resolve(strict=True)
    snap = compute_source_snapshot(root_res)
    cur_files = snap["files"]
    all_paths = list(cur_files.keys())
    inst_digests, inst_bundle = compute_instruction_digests(skills_dir)

    directly_stale: list[str] = list(all_paths)
    caller_impacted: list[str] = []
    unchanged_files: list[str] = []
    carried_findings: list[dict[str, Any]] = []
    invalidation_reasons: list[str] = []

    if baseline_path is not None:
        base = _load_json_strict(Path(baseline_path))
        if not isinstance(base, dict):
            raise ValueError("ERROR: baseline file must be a JSON object")

        global_stale = False
        base_inst = base.get("instruction_digests")
        if skills_dir is not None and isinstance(base_inst, dict) and base_inst != inst_digests:
            global_stale = True
            invalidation_reasons.append("instruction_digests_changed")
        if model is not None and base.get("model") is not None and base.get("model") != model:
            global_stale = True
            invalidation_reasons.append(f"model_changed:{base.get('model')}->{model}")
        if effort is not None and base.get("effort") is not None and base.get("effort") != effort:
            global_stale = True
            invalidation_reasons.append(f"effort_changed:{base.get('effort')}->{effort}")

        if not global_stale:
            raw_base_files = base.get("files", {})
            if not isinstance(raw_base_files, dict):
                raise ValueError("ERROR: baseline.files must be an object")
            base_hashes: dict[str, str] = {}
            for k, v in raw_base_files.items():
                if isinstance(v, dict) and isinstance(v.get("sha256"), str):
                    base_hashes[k] = v["sha256"]
                elif isinstance(v, str):
                    base_hashes[k] = v

            direct_set: set[str] = set()
            for rel, meta in cur_files.items():
                if base_hashes.get(rel) != meta["sha256"]:
                    direct_set.add(rel)
            # Deleted files also impact callers that depended on them.
            deleted = set(base_hashes.keys()) - set(cur_files.keys())

            dependents = _extract_file_dependencies(root_res, all_paths)
            impacted_set: set[str] = set()
            for changed in sorted(direct_set):
                for dep in dependents.get(changed, ()):
                    if dep not in direct_set:
                        impacted_set.add(dep)
            if deleted:
                invalidation_reasons.append(f"deleted_files:{len(deleted)}")

            stale_set = direct_set | impacted_set
            directly_stale = sorted(direct_set)
            caller_impacted = sorted(impacted_set)
            unchanged_files = sorted(set(all_paths) - stale_set)

            prior_findings = base.get("findings", [])
            if isinstance(prior_findings, list):
                unchanged_set = set(unchanged_files)
                for f in prior_findings:
                    if not isinstance(f, dict):
                        continue
                    ffile = f.get("file")
                    related = f.get("related_files", [])
                    rel_ok = isinstance(related, list) and all(
                        isinstance(rf, str) and rf in unchanged_set for rf in related
                    )
                    if isinstance(ffile, str) and ffile in unchanged_set and rel_ok:
                        if f.get("verdict") in ("confirmed", "primitive", "refuted", "not-applicable"):
                            carried_findings.append(f)

    stale_files = sorted(set(directly_stale) | set(caller_impacted))
    scheduled = stale_files if (stale_only and baseline_path is not None) else all_paths
    units = _partition_units(scheduled, unit_size)

    return {
        "schema_version": 1,
        "snapshot_sha256": snap["snapshot_sha256"],
        "model": model,
        "effort": effort,
        "instruction_digests": inst_digests,
        "instruction_bundle_sha256": inst_bundle,
        "unit_size": unit_size,
        "stale_only": bool(stale_only),
        "invalidation_reasons": invalidation_reasons,
        "files": cur_files,
        "directly_stale_files": directly_stale,
        "caller_impacted_files": caller_impacted,
        "stale_files": stale_files,
        "unchanged_files": unchanged_files,
        "carried_findings": carried_findings,
        "units": units,
    }


def _extract_known_ids(obj: Any) -> set[str]:
    ids: set[str] = set()
    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, str) and item.strip():
                ids.add(item.strip())
            elif isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"].strip():
                ids.add(item["id"].strip())
    elif isinstance(obj, dict):
        for key in ("known_finding_ids", "known_findings", "findings", "ids"):
            if key in obj:
                ids.update(_extract_known_ids(obj[key]))
    return ids


def _is_nonempty_str(val: Any) -> bool:
    return isinstance(val, str) and bool(val.strip())


def _is_str_or_str_list(val: Any) -> bool:
    if isinstance(val, str):
        return True
    if isinstance(val, list):
        return all(isinstance(x, str) for x in val)
    return False


def _validate_confidence(val: Any) -> bool:
    if type(val) is bool:
        return False
    if isinstance(val, (int, float)):
        fval = float(val)
        return math.isfinite(fval) and 0.0 <= fval <= 1.0
    if isinstance(val, str):
        return val.strip().lower() in VALID_CONFIDENCE_LABELS
    return False


def _purge_file(path: Path | None) -> bool:
    if path is None:
        return False
    try:
        if path.exists() or path.is_symlink():
            path.unlink()
            return True
    except OSError:
        return False
    return False


def _check_coverage(coverage_data: Any, meta_data: Any) -> tuple[list[str], list[str]]:
    """Return (schema_errors, incomplete_reasons). blocked NEVER counts as covered."""
    schema_errors: list[str] = []
    incomplete: list[str] = []

    if isinstance(meta_data, dict):
        run_status = meta_data.get("run_status") or meta_data.get("status")
        if run_status is not None:
            if not isinstance(run_status, str):
                schema_errors.append("meta.status/run_status must be a string")
            else:
                low = run_status.strip().lower()
                if low in INCOMPLETE_STATUSES or low not in COMPLETE_RUN_STATUSES:
                    incomplete.append(f"run_status={run_status!r} indicates incomplete execution")
        if meta_data.get("budget_capped") is True or meta_data.get("truncated") is True:
            incomplete.append("meta indicates budget_capped/truncated execution")

    if coverage_data is None:
        return schema_errors, incomplete

    if not isinstance(coverage_data, dict):
        schema_errors.append("coverage must be a JSON object")
        return schema_errors, incomplete

    cov_status = coverage_data.get("status") or coverage_data.get("run_status")
    if cov_status is not None:
        if not isinstance(cov_status, str):
            schema_errors.append("coverage.status must be a string")
        else:
            low = cov_status.strip().lower()
            if low in INCOMPLETE_STATUSES or low not in COMPLETE_RUN_STATUSES:
                incomplete.append(f"coverage status={cov_status!r} is incomplete")

    for bad_key in ("blocked", "skipped", "untested"):
        val = coverage_data.get(bad_key)
        if val is None:
            continue
        if type(val) is int:
            if val < 0:
                schema_errors.append(f"coverage.{bad_key} cannot be negative")
            elif val > 0:
                incomplete.append(f"coverage.{bad_key}={val} (blocked/skipped/untested cannot count as covered)")
        elif isinstance(val, list):
            if len(val) > 0:
                incomplete.append(f"coverage.{bad_key} has {len(val)} uncovered item(s)")
        else:
            schema_errors.append(f"coverage.{bad_key} must be an integer or list")

    units = coverage_data.get("units")
    if units is not None:
        if not isinstance(units, list):
            schema_errors.append("coverage.units must be a list")
        else:
            for idx, unit in enumerate(units):
                if not isinstance(unit, dict):
                    schema_errors.append(f"coverage.units[{idx}] must be an object")
                    continue
                ustatus = str(unit.get("status", "")).strip().lower()
                uid = unit.get("unit_id") or unit.get("id") or f"unit[{idx}]"
                if ustatus != "covered":
                    incomplete.append(f"unit {uid} status={ustatus!r} is not 'covered'")

    files_cov = coverage_data.get("files")
    if isinstance(files_cov, dict):
        for fname, fstatus in sorted(files_cov.items()):
            st_low = str(fstatus).strip().lower()
            if st_low != "covered":
                incomplete.append(f"file {fname} status={st_low!r} is not 'covered'")

    total = coverage_data.get("total")
    covered = coverage_data.get("covered")
    if total is not None and covered is not None:
        if type(total) is not int or type(covered) is not int or total < 0 or covered < 0:
            schema_errors.append("coverage.total and coverage.covered must be non-negative integers")
        elif covered < total:
            incomplete.append(f"coverage.covered ({covered}) < coverage.total ({total})")

    return schema_errors, incomplete


def evaluate_gate(
    findings_payload: Any,
    *,
    coverage_data: Any = None,
    meta_data: Any = None,
    baseline_known_data: Any = None,
    skills_dir: Path | str | None = None,
    root: Path | str | None = None,
    expected_snapshot: str | None = None,
    out_report: Path | None = None,
    purge_on_malformed: bool = False,
    formal: bool = False,
) -> tuple[int, dict[str, Any]]:
    """Fail-closed epistemic verification gate returning (exit_code, report_dict)."""
    errors: list[str] = []
    coverage_gaps: list[str] = []
    verifier_gaps: list[str] = []

    if meta_data is not None and not isinstance(meta_data, dict):
        errors.append("ERROR: meta payload must be a JSON object")
        meta_dict: dict[str, Any] = {}
    else:
        meta_dict = dict(meta_data) if isinstance(meta_data, dict) else {}

    # Extract findings list and optional top-level known_findings/coverage/meta.
    top_known_refs: list[str] = []
    if isinstance(findings_payload, list):
        findings_list = findings_payload
    elif isinstance(findings_payload, dict):
        raw_list = findings_payload.get("findings")
        if not isinstance(raw_list, list):
            errors.append("ERROR: findings payload object must contain a 'findings' list")
            findings_list = []
        else:
            findings_list = raw_list
        if coverage_data is None and "coverage" in findings_payload:
            coverage_data = findings_payload["coverage"]
        for kfield in ("known_findings", "known_finding_ids", "dedup_ids"):
            if kfield in findings_payload:
                val = findings_payload[kfield]
                if not isinstance(val, list):
                    errors.append(f"ERROR: findings.{kfield} must be a list")
                else:
                    for item in val:
                        if isinstance(item, str) and item.strip():
                            top_known_refs.append(item.strip())
                        elif isinstance(item, dict) and _is_nonempty_str(item.get("id")):
                            top_known_refs.append(item["id"].strip())
                        else:
                            errors.append(f"ERROR: invalid entry in findings.{kfield}")
    else:
        errors.append("ERROR: findings payload must be a JSON list or object containing 'findings'")
        findings_list = []

    # Instruction digests
    inst_digests: dict[str, str] = {}
    inst_bundle: str | None = None
    if skills_dir is not None:
        try:
            inst_digests, inst_bundle = compute_instruction_digests(skills_dir)
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
    elif "instruction_digests" in meta_dict:
        raw_inst = meta_dict["instruction_digests"]
        if not isinstance(raw_inst, dict) or not all(
            isinstance(k, str) and isinstance(v, str) and _SHA256_RE.match(v)
            for k, v in raw_inst.items()
        ):
            errors.append("ERROR: meta.instruction_digests must map relative paths to 64-hex SHA-256 digests")
        else:
            inst_digests = dict(raw_inst)
            h = hashlib.sha256()
            for k in sorted(inst_digests):
                h.update(f"{k}\x00{inst_digests[k]}\n".encode("utf-8"))
            inst_bundle = h.hexdigest()

    # Snapshot integrity check
    snap_actual: str | None = None
    effective_expected = expected_snapshot or meta_dict.get("expected_snapshot")
    if effective_expected is not None:
        if root is not None:
            try:
                snap = assert_source_unchanged(root, str(effective_expected))
                snap_actual = snap["snapshot_sha256"]
            except (SourceMutatedError, ValueError, OSError) as exc:
                errors.append(str(exc))
        elif "snapshot_sha256" in meta_dict:
            meta_snap = meta_dict["snapshot_sha256"]
            if not isinstance(meta_snap, str) or not _SHA256_RE.match(meta_snap):
                errors.append("ERROR: meta.snapshot_sha256 must be 64-hex SHA-256")
            elif meta_snap != effective_expected:
                errors.append(
                    f"ERROR: snapshot mismatch: expected {str(effective_expected)[:12]}..., "
                    f"meta recorded {meta_snap[:12]}..."
                )
            else:
                snap_actual = meta_snap
        else:
            errors.append("ERROR: --expected-snapshot requires --root or meta.snapshot_sha256")

    # Known findings allowlist from --baseline-known and --meta
    authorized_known_ids = _extract_known_ids(baseline_known_data) | _extract_known_ids(meta_dict)
    for ref_id in top_known_refs:
        if ref_id not in authorized_known_ids:
            errors.append(
                f"ERROR: fabricated or unknown known-finding ID {ref_id!r} "
                "(must exist in --baseline-known or --meta)"
            )

    # Validate each finding
    seen_ids: set[str] = set()
    blocking_ids: list[str] = []
    verdict_counts: dict[str, int] = {v: 0 for v in VALID_VERDICTS}
    formal_mode = bool(
        formal
        or meta_dict.get("formal") is True
        or str(meta_dict.get("verification_mode", "")).lower() == "formal"
    )
    default_finder = meta_dict.get("finder_agent_id")
    default_verifier = meta_dict.get("verifier_agent_id")

    for idx, finding in enumerate(findings_list):
        if not isinstance(finding, dict):
            errors.append(f"ERROR: findings[{idx}] must be a JSON object")
            continue

        missing = [k for k in REQUIRED_FINDING_FIELDS if k not in finding]
        if missing:
            errors.append(f"ERROR: findings[{idx}] missing required fields: {', '.join(missing)}")
            continue

        fid = finding["id"]
        if not _is_nonempty_str(fid):
            errors.append(f"ERROR: findings[{idx}].id must be a nonempty string")
            continue
        if fid in seen_ids:
            errors.append(f"ERROR: duplicate finding id: {fid!r}")
        seen_ids.add(fid)

        for str_key in ("title", "file", "controller", "before", "gain", "blast_radius"):
            if not _is_nonempty_str(finding[str_key]):
                errors.append(f"ERROR: finding {fid}: {str_key} must be nonempty text")

        line_val = finding["line"]
        if type(line_val) is not int or line_val < 1:
            errors.append(f"ERROR: finding {fid}: line must be a positive integer")

        if not _is_str_or_str_list(finding["counterevidence"]):
            errors.append(f"ERROR: finding {fid}: counterevidence must be a string or list of strings")
        if not _is_str_or_str_list(finding["proof_gaps"]):
            errors.append(f"ERROR: finding {fid}: proof_gaps must be a string or list of strings")

        verdict = finding["verdict"]
        needs_val_flag = (
            finding.get("needs_validation") is True
            or str(finding.get("status", "")).strip().lower() == "needs_validation"
            or verdict == "needs_validation"
        )
        if not isinstance(verdict, str) or verdict not in VALID_VERDICTS:
            errors.append(
                f"ERROR: finding {fid}: invalid verdict {verdict!r}; "
                f"must be one of {', '.join(VALID_VERDICTS)}"
            )
            if "severity" in finding and needs_val_flag:
                errors.append(
                    f"ERROR: finding {fid}: severity is forbidden on unclear or needs_validation findings"
                )
            continue

        verdict_counts[verdict] += 1

        if not _validate_confidence(finding["confidence"]):
            errors.append(
                f"ERROR: finding {fid}: confidence must be independent of severity "
                "(use high|medium|low or finite float in [0.0, 1.0])"
            )

        if "holds_if" in finding and finding["holds_if"] is not None:
            if not _is_nonempty_str(finding["holds_if"]):
                errors.append(f"ERROR: finding {fid}: holds_if must be nonempty text when provided")

        # Forbid severity on unclear or needs_validation
        if "severity" in finding:
            sev = finding["severity"]
            if verdict == "unclear" or needs_val_flag:
                errors.append(
                    f"ERROR: finding {fid}: severity is forbidden on unclear or needs_validation findings"
                )
            elif sev is not None:
                if not isinstance(sev, str) or sev.strip().lower() not in VALID_SEVERITIES:
                    errors.append(
                        f"ERROR: finding {fid}: severity must be one of {', '.join(VALID_SEVERITIES)}"
                    )

        # Known-finding root-cause dedup validation
        for kref in ("known_finding_id", "root_cause_id", "dedup_of"):
            if kref in finding and finding[kref] is not None:
                ref_val = finding[kref]
                if not _is_nonempty_str(ref_val):
                    errors.append(f"ERROR: finding {fid}: {kref} must be a nonempty string")
                elif ref_val.strip() not in authorized_known_ids:
                    errors.append(
                        f"ERROR: finding {fid}: fabricated or unknown {kref}={ref_val!r} "
                        "(not present in --baseline-known or --meta)"
                    )

        # Independent verifier requirement for blocking confirmed findings or formal verification
        is_blocking = verdict == "confirmed" and finding.get("blocking") is not False
        requires_indep = (
            is_blocking
            or (formal_mode and verdict in ("confirmed", "primitive"))
            or finding.get("requires_verification") is True
        )
        if requires_indep:
            finder = finding.get("finder_agent_id", default_finder)
            verifier = finding.get("verifier_agent_id", default_verifier)
            if not _is_nonempty_str(verifier):
                verifier_gaps.append(
                    f"ERROR: finding {fid} requires independent verifier (verifier_agent_id missing)"
                )
            elif _is_nonempty_str(finder) and verifier.strip().lower() == finder.strip().lower():
                verifier_gaps.append(
                    f"ERROR: finding {fid} requires independent verifier "
                    f"(verifier_agent_id {verifier!r} == finder_agent_id {finder!r})"
                )

        if is_blocking:
            blocking_ids.append(fid)

    # Coverage check
    cov_schema_errs, cov_incomplete = _check_coverage(coverage_data, meta_dict)
    errors.extend(f"ERROR: {e}" for e in cov_schema_errs)
    coverage_gaps.extend(f"ERROR: incomplete coverage: {c}" for c in cov_incomplete)

    purged_report = False
    if errors:
        exit_code = EXIT_MALFORMED
        decision = "MALFORMED"
        if purge_on_malformed or out_report is not None:
            purged_report = _purge_file(out_report)
    elif coverage_gaps:
        exit_code = EXIT_INCOMPLETE_COVERAGE
        decision = "INCOMPLETE_COVERAGE"
    elif verifier_gaps:
        exit_code = EXIT_VERIFIER_REQUIRED
        decision = "VERIFIER_REQUIRED"
    elif blocking_ids:
        exit_code = EXIT_BLOCKING_FINDINGS
        decision = "BLOCKING_FINDINGS"
    else:
        exit_code = EXIT_CLEAN
        decision = "CLEAN_PASS"

    report: dict[str, Any] = {
        "schema_version": 1,
        "exit_code": exit_code,
        "decision": decision,
        "finding_count": len(findings_list),
        "verdict_counts": verdict_counts,
        "blocking_finding_ids": blocking_ids,
        "snapshot_sha256": snap_actual,
        "instruction_digests": inst_digests,
        "instruction_bundle_sha256": inst_bundle,
        "purged_stale_report": purged_report,
        "errors": errors,
        "coverage_gaps": coverage_gaps,
        "verifier_gaps": verifier_gaps,
    }

    if out_report is not None and exit_code in (EXIT_CLEAN, EXIT_BLOCKING_FINDINGS):
        out_report.parent.mkdir(parents=True, exist_ok=True)
        out_report.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )

    return exit_code, report


def _parse_timestamp_epoch(value: str | int | float) -> tuple[float, str]:
    if type(value) is bool:
        raise ValueError("ERROR: timestamp cannot be a boolean")
    if isinstance(value, (int, float)):
        epoch = float(value)
        if not math.isfinite(epoch) or epoch < 0:
            raise ValueError(f"ERROR: invalid epoch timestamp: {value!r}")
        iso = datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat().replace("+00:00", "Z")
        return epoch, iso
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            raise ValueError("ERROR: empty timestamp")
        try:
            epoch = float(raw)
            if not math.isfinite(epoch) or epoch < 0:
                raise ValueError(f"ERROR: invalid numeric timestamp: {raw!r}")
            iso = datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat().replace("+00:00", "Z")
            return epoch, iso
        except ValueError:
            pass
        iso_norm = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
        dt = datetime.fromisoformat(iso_norm)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        epoch = dt.timestamp()
        iso = dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        return epoch, iso
    raise ValueError(f"ERROR: unsupported timestamp type: {type(value).__name__}")


def ledger_record(
    ledger_path: Path | str,
    fingerprint: str,
    verdict: str,
    verifier_id: str,
    verified_at: str | int | float | None = None,
) -> dict[str, Any]:
    """Append one immutable verification record to the JSONL death-condition ledger."""
    if not _is_nonempty_str(fingerprint):
        raise ValueError("ERROR: fingerprint must be a nonempty string")
    if verdict not in VALID_VERDICTS:
        raise ValueError(f"ERROR: verdict must be one of {', '.join(VALID_VERDICTS)}")
    if not _is_nonempty_str(verifier_id):
        raise ValueError("ERROR: verifier_id must be a nonempty string")

    if verified_at is None:
        now_dt = datetime.now(tz=timezone.utc)
        epoch = now_dt.timestamp()
        iso = now_dt.isoformat().replace("+00:00", "Z")
    else:
        epoch, iso = _parse_timestamp_epoch(verified_at)

    entry = {
        "finding_fingerprint": fingerprint.strip(),
        "verified_at": iso,
        "verified_at_epoch": epoch,
        "verdict": verdict,
        "verifier_id": verifier_id.strip(),
    }
    path = Path(ledger_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
    return entry


def ledger_check(
    ledger_path: Path | str,
    *,
    ttl_days: float = 14.0,
    fingerprint: str | None = None,
    now: str | int | float | None = None,
) -> tuple[int, dict[str, Any]]:
    """Evaluate carried findings against append-only death-condition ledger and TTL.

    Any newer 'refuted' verdict OR same-second tie with 'refuted' invalidates the finding.
    Entries older than ttl_days return 'stale'.
    """
    if type(ttl_days) is bool or not isinstance(ttl_days, (int, float)) or not math.isfinite(float(ttl_days)) or ttl_days < 0:
        raise ValueError("ERROR: ttl_days must be a finite number >= 0")

    now_epoch = (
        datetime.now(tz=timezone.utc).timestamp()
        if now is None
        else _parse_timestamp_epoch(now)[0]
    )

    path = Path(ledger_path)
    if not path.is_file():
        raise ValueError(f"ERROR: ledger file does not exist: {ledger_path}")

    by_fp: dict[str, list[dict[str, Any]]] = {}
    with path.open("r", encoding="utf-8-sig") as stream:
        for lineno, raw_line in enumerate(stream, start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
            except ValueError as exc:
                raise ValueError(f"ERROR: malformed ledger JSON at line {lineno}: {exc}") from exc
            if not isinstance(obj, dict):
                raise ValueError(f"ERROR: ledger line {lineno} must be a JSON object")
            fp = obj.get("finding_fingerprint")
            verdict = obj.get("verdict")
            vid = obj.get("verifier_id")
            raw_ts = obj.get("verified_at_epoch", obj.get("verified_at"))
            if not _is_nonempty_str(fp) or verdict not in VALID_VERDICTS or not _is_nonempty_str(vid) or raw_ts is None:
                raise ValueError(f"ERROR: ledger line {lineno} missing or invalid required fields")
            epoch, iso = _parse_timestamp_epoch(raw_ts)
            by_fp.setdefault(fp.strip(), []).append({
                "finding_fingerprint": fp.strip(),
                "verified_at": iso,
                "verified_at_epoch": epoch,
                "verified_at_sec": int(math.floor(epoch)),
                "verdict": verdict,
                "verifier_id": vid.strip(),
            })

    target_fps = [fingerprint.strip()] if fingerprint else sorted(by_fp.keys())
    entries_out: dict[str, dict[str, Any]] = {}
    valid_fps: list[str] = []
    invalidated_fps: list[str] = []
    stale_fps: list[str] = []
    missing_fps: list[str] = []

    for fp in target_fps:
        records = by_fp.get(fp)
        if not records:
            missing_fps.append(fp)
            entries_out[fp] = {"status": "missing", "valid": False, "reason": "not_found"}
            continue

        max_sec = max(r["verified_at_sec"] for r in records)
        latest_second_records = [r for r in records if r["verified_at_sec"] == max_sec]
        refuted_at_latest = [r for r in latest_second_records if r["verdict"] == "refuted"]

        if refuted_at_latest:
            chosen = max(refuted_at_latest, key=lambda r: r["verified_at_epoch"])
            invalidated_fps.append(fp)
            entries_out[fp] = {
                "status": "invalidated",
                "valid": False,
                "reason": "refuted",
                "verdict": "refuted",
                "verified_at": chosen["verified_at"],
                "verifier_id": chosen["verifier_id"],
                "age_days": round((now_epoch - chosen["verified_at_epoch"]) / 86400.0, 4),
            }
            continue

        chosen = max(latest_second_records, key=lambda r: r["verified_at_epoch"])
        age_days = (now_epoch - chosen["verified_at_epoch"]) / 86400.0
        if age_days > float(ttl_days):
            stale_fps.append(fp)
            entries_out[fp] = {
                "status": "stale",
                "valid": False,
                "reason": "expired_ttl",
                "verdict": chosen["verdict"],
                "verified_at": chosen["verified_at"],
                "verifier_id": chosen["verifier_id"],
                "age_days": round(age_days, 4),
            }
        elif chosen["verdict"] in ("confirmed", "primitive"):
            valid_fps.append(fp)
            entries_out[fp] = {
                "status": "valid",
                "valid": True,
                "reason": "fresh_verified",
                "verdict": chosen["verdict"],
                "verified_at": chosen["verified_at"],
                "verifier_id": chosen["verifier_id"],
                "age_days": round(age_days, 4),
            }
        else:
            invalidated_fps.append(fp)
            entries_out[fp] = {
                "status": "not_carried",
                "valid": False,
                "reason": f"verdict_{chosen['verdict']}",
                "verdict": chosen["verdict"],
                "verified_at": chosen["verified_at"],
                "verifier_id": chosen["verifier_id"],
                "age_days": round(age_days, 4),
            }

    ok = not invalidated_fps and not stale_fps and not missing_fps
    result = {
        "schema_version": 1,
        "ttl_days": float(ttl_days),
        "valid": valid_fps,
        "invalidated": invalidated_fps,
        "stale": stale_fps,
        "missing": missing_fps,
        "entries": entries_out,
    }
    return (EXIT_CLEAN if ok else EXIT_BLOCKING_FINDINGS), result


def _sample_finding(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "F-001",
        "title": "Cross-tenant cache read bypass",
        "file": "app/cache.py",
        "line": 42,
        "controller": "authenticated tenant B caller",
        "before": "no access to tenant A documents",
        "gain": "reads tenant A cached document body",
        "blast_radius": "all cached tenant documents",
        "counterevidence": ["checked middleware; cache hit returns before authz check"],
        "proof_gaps": [],
        "verdict": "confirmed",
        "confidence": "high",
        "severity": "high",
        "finder_agent_id": "finder-1",
        "verifier_agent_id": "verifier-2",
    }
    base.update(overrides)
    return base


def self_test() -> list[str]:
    """Run deterministic self-tests across plan, snapshot, gate (0/1/2/3/4), and ledger."""
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        repo = root / "repo"
        repo.mkdir()
        (repo / "core.py").write_text("def compute(x):\n    return x + 1\n", encoding="utf-8", newline="\n")
        (repo / "caller.py").write_text("from core import compute\ndef run():\n    return compute(1)\n", encoding="utf-8", newline="\n")
        (repo / "leaf.py").write_text("def unrelated():\n    return 0\n", encoding="utf-8", newline="\n")
        skills = root / "skills"
        skills.mkdir()
        (skills / "SKILL.md").write_text("# Audit Skill\n", encoding="utf-8", newline="\n")

        # 1. Plan + baseline stale-only scheduling (direct + caller-impacted, carry unchanged)
        p1 = plan_units(repo, unit_size=2, skills_dir=skills, model="m1", effort="high")
        baseline = dict(p1)
        baseline["findings"] = [_sample_finding(id="F-LEAF", file="leaf.py", verdict="refuted")]
        base_path = root / "baseline.json"
        base_path.write_text(json.dumps(baseline), encoding="utf-8", newline="\n")

        (repo / "core.py").write_text("def compute(x):\n    return x + 2\n", encoding="utf-8", newline="\n")
        p2 = plan_units(repo, unit_size=2, skills_dir=skills, baseline_path=base_path, stale_only=True, model="m1", effort="high")
        if p2["directly_stale_files"] != ["core.py"] or p2["caller_impacted_files"] != ["caller.py"]:
            failures.append(f"stale-only missed caller impact: {p2['directly_stale_files']} / {p2['caller_impacted_files']}")
        if "leaf.py" not in p2["unchanged_files"] or len(p2["carried_findings"]) != 1:
            failures.append("stale-only failed to carry finding on unchanged leaf.py")

        # 2. assert_source_unchanged detects mid-run mutation
        try:
            assert_source_unchanged(repo, p1["snapshot_sha256"])
            failures.append("assert_source_unchanged failed to reject mutated repo")
        except SourceMutatedError:
            pass

        # 3. Gate exit codes 0, 1, 2 (with stale report purge), 3, 4
        cov_ok = {"status": "complete", "units": [{"unit_id": "unit-001", "status": "covered"}]}
        code0, _ = evaluate_gate([_sample_finding(verdict="refuted")], coverage_data=cov_ok, root=repo, expected_snapshot=p2["snapshot_sha256"])
        if code0 != EXIT_CLEAN:
            failures.append(f"expected exit 0, got {code0}")

        code1, _ = evaluate_gate([_sample_finding(verdict="confirmed")], coverage_data=cov_ok)
        if code1 != EXIT_BLOCKING_FINDINGS:
            failures.append(f"expected exit 1, got {code1}")

        stale_report = root / "report.json"
        stale_report.write_text('{"stale": true}\n', encoding="utf-8", newline="\n")
        code2, _ = evaluate_gate(
            [_sample_finding(verdict="unclear", severity="high")],
            coverage_data=cov_ok,
            out_report=stale_report,
            purge_on_malformed=True,
        )
        if code2 != EXIT_MALFORMED or stale_report.exists():
            failures.append(f"expected exit 2 + report purge, got code={code2}, exists={stale_report.exists()}")

        code3, _ = evaluate_gate(
            [_sample_finding(verdict="confirmed", finder_agent_id="same", verifier_agent_id="same")],
            coverage_data=cov_ok,
        )
        if code3 != EXIT_VERIFIER_REQUIRED:
            failures.append(f"expected exit 3 for verifier==finder, got {code3}")

        cov_blocked = {"status": "complete", "units": [{"unit_id": "unit-001", "status": "blocked"}]}
        code4, _ = evaluate_gate([_sample_finding(verdict="refuted")], coverage_data=cov_blocked)
        if code4 != EXIT_INCOMPLETE_COVERAGE:
            failures.append(f"expected exit 4 for blocked unit, got {code4}")

        # 4. Death-condition ledger: same-second refuted tie + TTL expiry
        ledger = root / "verifications.jsonl"
        ledger_record(ledger, "fp-tie", "confirmed", "v1", verified_at=1700000100)
        ledger_record(ledger, "fp-tie", "refuted", "v2", verified_at=1700000100)
        ledger_record(ledger, "fp-old", "confirmed", "v1", verified_at=1700000000)
        ledger_record(ledger, "fp-fresh", "confirmed", "v1", verified_at=1700000000 + 15 * 86400)
        lcode, lres = ledger_check(ledger, ttl_days=14, now=1700000000 + 16 * 86400)
        if lcode != 1 or lres["entries"]["fp-tie"]["status"] != "invalidated":
            failures.append(f"same-second refuted tie failed: {lres}")
        if lres["entries"]["fp-old"]["status"] != "stale":
            failures.append(f"TTL expiry failed: {lres}")
        if lres["entries"]["fp-fresh"]["status"] != "valid":
            failures.append(f"fresh entry failed: {lres}")

    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="PDE deterministic audit packet planner, fail-closed gate, and verification ledger"
    )
    parser.add_argument("--self-test", action="store_true", help="Run built-in self-tests")
    sub = parser.add_subparsers(dest="cmd")

    p_plan = sub.add_parser("plan", help="Partition repo files into deterministic audit units")
    p_plan.add_argument("--root", type=Path, required=True)
    p_plan.add_argument("--unit-size", type=int, default=12)
    p_plan.add_argument("--skills-dir", type=Path, default=None)
    p_plan.add_argument("--baseline", type=Path, default=None)
    p_plan.add_argument("--stale-only", action="store_true")
    p_plan.add_argument("--model", type=str, default=None)
    p_plan.add_argument("--effort", type=str, default=None)
    p_plan.add_argument("--json", action="store_true")

    p_snap = sub.add_parser("snapshot", help="Compute or assert repository source snapshot SHA-256")
    p_snap.add_argument("--root", type=Path, required=True)
    p_snap.add_argument("--expected-snapshot", type=str, default=None)
    p_snap.add_argument("--json", action="store_true")

    p_gate = sub.add_parser("gate", help="Fail-closed epistemic verification gate (exit 0/1/2/3/4)")
    p_gate.add_argument("--findings", type=Path, required=True)
    p_gate.add_argument("--coverage", type=Path, default=None)
    p_gate.add_argument("--meta", type=Path, default=None)
    p_gate.add_argument("--baseline-known", type=Path, default=None)
    p_gate.add_argument("--skills-dir", type=Path, default=None)
    p_gate.add_argument("--root", type=Path, default=None)
    p_gate.add_argument("--expected-snapshot", type=str, default=None)
    p_gate.add_argument("--out-report", type=Path, default=None)
    p_gate.add_argument("--purge-on-malformed", action="store_true")
    p_gate.add_argument("--formal", action="store_true")
    p_gate.add_argument("--json", action="store_true")

    p_lrec = sub.add_parser("ledger-record", help="Append verification entry to death-condition ledger")
    p_lrec.add_argument("--ledger", type=Path, required=True)
    p_lrec.add_argument("--fingerprint", type=str, required=True)
    p_lrec.add_argument("--verdict", type=str, required=True)
    p_lrec.add_argument("--verifier-id", type=str, required=True)
    p_lrec.add_argument("--verified-at", type=str, default=None)
    p_lrec.add_argument("--json", action="store_true")

    p_lchk = sub.add_parser("ledger-check", help="Check carried findings against death-condition ledger & TTL")
    p_lchk.add_argument("--ledger", type=Path, required=True)
    p_lchk.add_argument("--ttl-days", type=float, default=14.0)
    p_lchk.add_argument("--fingerprint", type=str, default=None)
    p_lchk.add_argument("--now", type=str, default=None)
    p_lchk.add_argument("--json", action="store_true")

    args = parser.parse_args(argv)

    if args.self_test:
        failures = self_test()
        if failures:
            for item in failures:
                print(f"ERROR: self-test failed: {item}", file=sys.stderr)
            return 1
        print("OK: pde_audit.py self-test passed (4/4 suites).")
        return 0

    if not args.cmd:
        parser.print_help(sys.stderr)
        return EXIT_MALFORMED

    try:
        if args.cmd == "plan":
            result = plan_units(
                args.root,
                unit_size=args.unit_size,
                skills_dir=args.skills_dir,
                baseline_path=args.baseline,
                stale_only=args.stale_only,
                model=args.model,
                effort=args.effort,
            )
            if args.json:
                print(json.dumps(result, indent=2, ensure_ascii=False))
            else:
                print(
                    f"Plan: snapshot={result['snapshot_sha256'][:12]} "
                    f"units={len(result['units'])} stale={len(result['stale_files'])} "
                    f"carried={len(result['carried_findings'])}"
                )
            return EXIT_CLEAN

        if args.cmd == "snapshot":
            if args.expected_snapshot:
                snap = assert_source_unchanged(args.root, args.expected_snapshot)
            else:
                snap = compute_source_snapshot(args.root)
            if args.json:
                print(json.dumps(snap, indent=2, ensure_ascii=False))
            else:
                print(f"Snapshot: {snap['snapshot_sha256']} ({snap['file_count']} files)")
            return EXIT_CLEAN

        if args.cmd == "gate":
            try:
                findings_payload = _load_json_strict(args.findings)
                cov_data = _load_json_strict(args.coverage) if args.coverage else None
                meta_data = _load_json_strict(args.meta) if args.meta else None
                known_data = _load_json_strict(args.baseline_known) if args.baseline_known else None
            except (OSError, ValueError) as exc:
                if args.purge_on_malformed or args.out_report is not None:
                    _purge_file(args.out_report)
                print(f"ERROR: failed to load gate input JSON: {exc}", file=sys.stderr)
                return EXIT_MALFORMED

            code, report = evaluate_gate(
                findings_payload,
                coverage_data=cov_data,
                meta_data=meta_data,
                baseline_known_data=known_data,
                skills_dir=args.skills_dir,
                root=args.root,
                expected_snapshot=args.expected_snapshot,
                out_report=args.out_report,
                purge_on_malformed=args.purge_on_malformed,
                formal=args.formal,
            )
            if args.json:
                print(json.dumps(report, indent=2, ensure_ascii=False))
            else:
                print(
                    f"Gate: {report['decision']} (exit={code}, findings={report['finding_count']}, "
                    f"blocking={len(report['blocking_finding_ids'])})"
                )
            for msg in report["errors"] + report["coverage_gaps"] + report["verifier_gaps"]:
                print(msg, file=sys.stderr)
            return code

        if args.cmd == "ledger-record":
            entry = ledger_record(
                args.ledger,
                args.fingerprint,
                args.verdict,
                args.verifier_id,
                verified_at=args.verified_at,
            )
            if args.json:
                print(json.dumps(entry, indent=2, ensure_ascii=False))
            else:
                print(f"Recorded {entry['finding_fingerprint']} -> {entry['verdict']} ({entry['verified_at']})")
            return EXIT_CLEAN

        if args.cmd == "ledger-check":
            code, res = ledger_check(
                args.ledger,
                ttl_days=args.ttl_days,
                fingerprint=args.fingerprint,
                now=args.now,
            )
            if args.json:
                print(json.dumps(res, indent=2, ensure_ascii=False))
            else:
                print(
                    f"Ledger: valid={len(res['valid'])} invalidated={len(res['invalidated'])} "
                    f"stale={len(res['stale'])} missing={len(res['missing'])}"
                )
            return code

    except (SourceMutatedError, OSError, ValueError) as exc:
        msg = str(exc)
        if not msg.startswith("ERROR:"):
            msg = f"ERROR: {msg}"
        print(msg, file=sys.stderr)
        return EXIT_MALFORMED

    return EXIT_MALFORMED


if __name__ == "__main__":
    raise SystemExit(main())
