#!/usr/bin/env python3
"""Deterministic hostile-repo preflight recon and cold-reference slicer.

Zero-dependency Python 3.11+ stdlib sidecar for Proof-Driven Engineering (PDE).
MIT License.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any, Mapping


DEFAULT_RECON_MAX_BYTES = 4096
DEFAULT_SLICE_MAX_BYTES = 6144

ALWAYS_REVIEW_BASENAMES = frozenset({
    "AGENTS.md",
    "CLAUDE.md",
    "GEMINI.md",
    "SKILL.md",
    "CODEOWNERS",
})

LOCKFILE_NAMES = frozenset({
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "Cargo.lock",
    "poetry.lock",
    "Pipfile.lock",
    "composer.lock",
    "Gemfile.lock",
    "go.sum",
    "uv.lock",
    "bun.lock",
    "bun.lockb",
    "flake.lock",
    "packages.lock.json",
    "shrinkwrap.yaml",
    "npm-shrinkwrap.json",
})

NOISE_DIR_NAMES = frozenset({
    ".git",
    "node_modules",
    "vendor",
    "third_party",
    "dist",
    "build",
    "target",
    "out",
    ".next",
    ".nuxt",
    "__pycache__",
    ".venv",
    "venv",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "coverage",
    "htmlcov",
    ".eggs",
    ".parcel-cache",
    ".turbo",
})

NOISE_SUFFIXES = (
    ".min.js",
    ".min.css",
    ".bundle.js",
    ".chunk.js",
    ".map",
    ".pb.go",
    "_pb2.py",
    "_pb2_grpc.py",
    ".pyc",
    ".pyo",
    ".pyd",
    ".so",
    ".dll",
    ".dylib",
    ".exe",
    ".o",
    ".a",
    ".obj",
    ".class",
    ".wasm",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".svg",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".tgz",
    ".bz2",
    ".xz",
    ".7z",
    ".whl",
    ".jar",
    ".ttf",
    ".woff",
    ".woff2",
    ".eot",
)

SOURCE_EXTENSIONS = frozenset({
    ".py",
    ".rs",
    ".js",
    ".mjs",
    ".cjs",
    ".jsx",
    ".ts",
    ".tsx",
    ".go",
})

STRIPPED_GIT_ENV_EXACT = frozenset({
    "GIT_CONFIG_COUNT",
    "GIT_CONFIG_PARAMETERS",
    "GIT_EXTERNAL_DIFF",
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
    "GIT_SSH",
    "GIT_SSH_COMMAND",
    "GIT_ASKPASS",
    "GIT_EXEC_PATH",
    "GIT_CONFIG",
    "GIT_CONFIG_GLOBAL",
    "GIT_CONFIG_SYSTEM",
})

_GIT_SECTION_RE = re.compile(
    r'^\s*\[([A-Za-z0-9-]+)(?:\s+"((?:\\.|[^"\\])*)")?\]\s*(?:[#;].*)?$'
)
_GIT_KV_RE = re.compile(r"^\s*([A-Za-z0-9-]+)(?:\s*=\s*(.*))?$")
_ATTR_DRIVER_RE = re.compile(r"(?:^|\s)(diff|filter)=([^\s]+)")

_PY_BUILTIN_SKIP = frozenset({
    "len", "str", "int", "float", "bool", "dict", "list", "set", "tuple",
    "range", "print", "type", "isinstance", "issubclass", "getattr", "setattr",
    "hasattr", "open", "min", "max", "sum", "any", "all", "sorted", "enumerate",
    "zip", "map", "filter", "super", "ValueError", "TypeError", "KeyError",
    "RuntimeError", "OSError", "Exception", "Path", "format", "append", "extend",
    "get", "items", "keys", "values", "strip", "split", "join", "replace",
})

_NON_PY_DEF_PATTERNS = {
    ".rs": re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+([A-Za-z_][A-Za-z0-9_]*)\b"),
    ".go": re.compile(r"^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*\("),
    ".js": re.compile(
        r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\(|"
        r"(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>)"
    ),
    ".mjs": re.compile(
        r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\(|"
        r"(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>)"
    ),
    ".cjs": re.compile(
        r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\(|"
        r"(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>)"
    ),
    ".jsx": re.compile(
        r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\(|"
        r"(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>)"
    ),
    ".ts": re.compile(
        r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*[<(]|"
        r"(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>)"
    ),
    ".tsx": re.compile(
        r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*[<(]|"
        r"(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>)"
    ),
}

_WORD_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_.-]{1,}")
_STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "that", "this", "into", "over", "under",
    "when", "where", "what", "which", "only", "must", "not", "use", "using", "are",
    "was", "were", "have", "has", "had", "can", "will", "should", "may", "all",
    "any", "but", "out", "about", "after", "before", "between", "each", "more",
})


class UnsafePathError(ValueError):
    """Raised when a path escapes root, follows a forbidden symlink, or is non-regular."""


class SafeGitError(RuntimeError):
    """Raised when a repository's git metadata fails safety verification."""


def _null_device() -> str:
    return "NUL" if os.name == "nt" else "/dev/null"


def _strip_git_inline_comment(raw: str) -> str:
    out: list[str] = []
    in_quote = False
    escaped = False
    for ch in raw:
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == '"':
            in_quote = not in_quote
            continue
        if not in_quote and ch in ("#", ";"):
            break
        out.append(ch)
    return "".join(out).strip()


def _unescape_git_subsection(raw: str) -> str:
    return re.sub(r"\\(.)", r"\1", raw)


def safe_read(
    path: Path | str,
    root: Path | str,
    *,
    max_bytes: int | None = None,
    allow_internal_symlinks: bool = False,
) -> bytes:
    """Safely read a regular file confined inside root.

    Refuses symlinks escaping root (and all symlinks unless allow_internal_symlinks=True),
    uses O_NOFOLLOW where supported, and checks os.lstat/os.fstat S_ISREG before reading
    so FIFOs, sockets, and device nodes can never hang or leak host data.
    """
    raw_str = str(path)
    if "\x00" in raw_str:
        raise UnsafePathError("ERROR: path contains NUL byte")

    root_raw = Path(root)
    root_resolved = root_raw.resolve(strict=True)
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root_resolved / candidate
    else:
        try:
            candidate = root_resolved / candidate.relative_to(root_raw)
        except ValueError:
            pass

    # Check every ancestor component inside root for symlink escapes before touching target.
    try:
        rel_parts = candidate.relative_to(root_resolved).parts
    except ValueError:
        try:
            resolved_check = candidate.resolve(strict=False)
        except OSError as exc:
            raise UnsafePathError(f"ERROR: cannot resolve path {raw_str}: {exc}") from exc
        if not resolved_check.is_relative_to(root_resolved):
            raise UnsafePathError(f"ERROR: path escapes root: {raw_str}")
        rel_parts = resolved_check.relative_to(root_resolved).parts

    walk = root_resolved
    for part in rel_parts[:-1]:
        if part in ("", "."):
            continue
        if part == "..":
            raise UnsafePathError(f"ERROR: traversal component '..' refused: {raw_str}")
        walk = walk / part
        try:
            pst = os.lstat(walk)
        except OSError as exc:
            raise UnsafePathError(f"ERROR: unreadable parent {walk}: {exc}") from exc
        if stat.S_ISLNK(pst.st_mode):
            try:
                pres = walk.resolve(strict=True)
            except OSError as exc:
                raise UnsafePathError(f"ERROR: dangling parent symlink {walk}: {exc}") from exc
            if not pres.is_relative_to(root_resolved):
                raise UnsafePathError(f"ERROR: symlinked parent directory escapes root: {raw_str}")
            if not allow_internal_symlinks:
                raise UnsafePathError(f"ERROR: symlinked parent directory refused: {raw_str}")

    target = candidate
    try:
        lst = os.lstat(target)
    except OSError as exc:
        raise UnsafePathError(f"ERROR: cannot lstat file {raw_str}: {exc}") from exc

    if stat.S_ISLNK(lst.st_mode):
        try:
            resolved_target = target.resolve(strict=True)
        except OSError as exc:
            raise UnsafePathError(f"ERROR: broken or escaping symlink {raw_str}: {exc}") from exc
        if not resolved_target.is_relative_to(root_resolved):
            raise UnsafePathError(f"ERROR: symlink escapes root: {raw_str}")
        if not allow_internal_symlinks:
            raise UnsafePathError(f"ERROR: symlink refused: {raw_str}")
        target = resolved_target
        try:
            lst = os.lstat(target)
        except OSError as exc:
            raise UnsafePathError(f"ERROR: cannot lstat symlink target {raw_str}: {exc}") from exc

    if not stat.S_ISREG(lst.st_mode):
        raise UnsafePathError(f"ERROR: non-regular file refused (FIFO/socket/device/dir): {raw_str}")

    try:
        final_resolved = target.resolve(strict=True)
    except OSError as exc:
        raise UnsafePathError(f"ERROR: cannot resolve file {raw_str}: {exc}") from exc
    if not final_resolved.is_relative_to(root_resolved):
        raise UnsafePathError(f"ERROR: resolved path escapes root: {raw_str}")

    flags = os.O_RDONLY
    flags |= getattr(os, "O_NOFOLLOW", 0)
    flags |= getattr(os, "O_NONBLOCK", 0)
    flags |= getattr(os, "O_BINARY", 0)

    try:
        fd = os.open(str(target), flags)
    except OSError as exc:
        raise UnsafePathError(f"ERROR: unable to safely open {raw_str}: {exc}") from exc

    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode):
            raise UnsafePathError(f"ERROR: opened descriptor is not a regular file: {raw_str}")
        if os.name != "nt" and lst.st_ino and (fst.st_ino != lst.st_ino or fst.st_dev != lst.st_dev):
            raise UnsafePathError(f"ERROR: concurrent path swap detected while opening {raw_str}")
    except BaseException:
        os.close(fd)
        raise

    with os.fdopen(fd, "rb") as stream:
        if max_bytes is None:
            return stream.read()
        return stream.read(max(0, max_bytes))


def _parse_git_config_file(
    cfg_path: Path,
    root: Path,
    *,
    visited: set[Path] | None = None,
) -> dict[str, Any]:
    if visited is None:
        visited = set()
    resolved = cfg_path.resolve(strict=True)
    if resolved in visited:
        return {
            "diff_drivers": set(),
            "filter_drivers": set(),
            "core_worktree": None,
            "sparse_checkout": False,
            "warnings": [],
        }
    visited.add(resolved)

    data = safe_read(cfg_path, root, max_bytes=2 * 1024 * 1024)
    text = data.decode("utf-8", errors="replace")

    diff_drivers: set[str] = set()
    filter_drivers: set[str] = set()
    core_worktree: str | None = None
    sparse_checkout = False
    warnings: list[str] = []

    section = ""
    subsection: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        sec_m = _GIT_SECTION_RE.match(raw_line)
        if sec_m:
            section = sec_m.group(1).lower()
            subsection = _unescape_git_subsection(sec_m.group(2)) if sec_m.group(2) is not None else None
            if section == "diff" and subsection:
                diff_drivers.add(subsection)
            elif section == "filter" and subsection:
                filter_drivers.add(subsection)
            continue

        kv_m = _GIT_KV_RE.match(raw_line)
        if not kv_m:
            continue
        key = kv_m.group(1).lower()
        val = _strip_git_inline_comment(kv_m.group(2) or "")

        if section == "core" and subsection is None:
            if key == "worktree" and val:
                core_worktree = val
            elif key == "sparsecheckout" and val.lower() in ("true", "yes", "1", "on"):
                sparse_checkout = True
        elif section in ("include", "includeif") and key == "path" and val:
            inc_path = Path(val)
            if not inc_path.is_absolute():
                inc_path = cfg_path.parent / inc_path
            try:
                inc_res = inc_path.resolve(strict=True)
                if inc_res.is_relative_to(root.resolve(strict=True)):
                    sub = _parse_git_config_file(inc_res, root, visited=visited)
                    diff_drivers.update(sub["diff_drivers"])
                    filter_drivers.update(sub["filter_drivers"])
                    if sub["core_worktree"] is not None:
                        core_worktree = sub["core_worktree"]
                    sparse_checkout = sparse_checkout or sub["sparse_checkout"]
                    warnings.extend(sub["warnings"])
                else:
                    warnings.append(f"ignored out-of-root git include: {val}")
            except (OSError, UnsafePathError):
                warnings.append(f"ignored unreadable git include: {val}")

    return {
        "diff_drivers": diff_drivers,
        "filter_drivers": filter_drivers,
        "core_worktree": core_worktree,
        "sparse_checkout": sparse_checkout,
        "warnings": warnings,
    }


def _scan_gitattributes_drivers(root: Path) -> tuple[set[str], set[str], bool]:
    diff_drivers: set[str] = set()
    filter_drivers: set[str] = set()
    has_lfs = False
    attr_candidates: list[Path] = []
    root_res = root.resolve(strict=True)
    for fixed in (root_res / ".gitattributes", root_res / ".git" / "info" / "attributes"):
        if fixed.exists():
            attr_candidates.append(fixed)
    # Also scan nested .gitattributes safely without following symlinks or noise dirs.
    stack: list[Path] = [root_res]
    while stack:
        cur = stack.pop()
        try:
            entries = sorted(os.scandir(cur), key=lambda e: e.name)
        except OSError:
            continue
        for entry in entries:
            full = Path(entry.path)
            try:
                lst = os.lstat(full)
            except OSError:
                continue
            if stat.S_ISLNK(lst.st_mode):
                continue
            if stat.S_ISDIR(lst.st_mode):
                if entry.name not in NOISE_DIR_NAMES:
                    stack.append(full)
            elif entry.name == ".gitattributes" and full != root_res / ".gitattributes":
                attr_candidates.append(full)

    for attr_path in attr_candidates:
        try:
            content = safe_read(attr_path, root_res, max_bytes=512 * 1024).decode("utf-8", errors="replace")
        except UnsafePathError:
            continue
        for line in content.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            for kind, name in _ATTR_DRIVER_RE.findall(stripped):
                if kind == "diff":
                    diff_drivers.add(name)
                elif kind == "filter":
                    filter_drivers.add(name)
                    if name == "lfs":
                        has_lfs = True
    return diff_drivers, filter_drivers, has_lfs


def inspect_git_dir(root: Path) -> dict[str, Any]:
    """Safely inspect .git metadata before invoking git; rejects core.worktree mismatch."""
    root_resolved = Path(root).resolve(strict=True)
    dot_git = root_resolved / ".git"
    info: dict[str, Any] = {
        "is_git_repo": False,
        "git_dir": None,
        "diff_drivers": set(),
        "filter_drivers": set(),
        "sparse_checkout": False,
        "lfs_attributes": False,
        "warnings": [],
    }
    try:
        st = os.lstat(dot_git)
    except OSError:
        return info

    if stat.S_ISLNK(st.st_mode):
        try:
            target = dot_git.resolve(strict=True)
        except OSError as exc:
            raise SafeGitError(f"ERROR: broken .git symlink: {exc}") from exc
        if not target.is_relative_to(root_resolved):
            raise SafeGitError("ERROR: .git symlink escapes repository root")
        git_dir = target
    elif stat.S_ISDIR(st.st_mode):
        git_dir = dot_git
    elif stat.S_ISREG(st.st_mode):
        raw = safe_read(dot_git, root_resolved, max_bytes=8192).decode("utf-8", errors="replace").strip()
        if not raw.startswith("gitdir:"):
            raise SafeGitError("ERROR: malformed .git pointer file (missing 'gitdir:' prefix)")
        rel_gitdir = raw.split(":", 1)[1].strip()
        git_dir = Path(rel_gitdir)
        if not git_dir.is_absolute():
            git_dir = (root_resolved / git_dir).resolve(strict=False)
        else:
            git_dir = git_dir.resolve(strict=False)
        if not git_dir.is_dir():
            raise SafeGitError(f"ERROR: .git pointer target does not exist: {rel_gitdir}")
    else:
        raise SafeGitError("ERROR: .git is not a regular file or directory")

    info["is_git_repo"] = True
    info["git_dir"] = git_dir

    cfg_root = root_resolved if git_dir.is_relative_to(root_resolved) else git_dir
    cfg_path = git_dir / "config"
    if cfg_path.exists():
        parsed = _parse_git_config_file(cfg_path, cfg_root)
        info["diff_drivers"].update(parsed["diff_drivers"])
        info["filter_drivers"].update(parsed["filter_drivers"])
        info["sparse_checkout"] = parsed["sparse_checkout"]
        info["warnings"].extend(parsed["warnings"])

        wt = parsed["core_worktree"]
        if wt is not None:
            wt_path = Path(wt)
            if not wt_path.is_absolute():
                wt_resolved = (git_dir / wt_path).resolve(strict=False)
            else:
                wt_resolved = wt_path.resolve(strict=False)
            if wt_resolved != root_resolved:
                raise SafeGitError(
                    f"ERROR: core.worktree mismatch: configured {wt!r} resolves to "
                    f"{wt_resolved}, expected repository root {root_resolved}"
                )

    if (git_dir / "info" / "sparse-checkout").exists():
        info["sparse_checkout"] = True

    commondir_file = git_dir / "commondir"
    if commondir_file.is_file() and not commondir_file.is_symlink():
        try:
            rel_common = safe_read(commondir_file, cfg_root, max_bytes=4096).decode("utf-8", errors="replace").strip()
            common_dir = (git_dir / rel_common).resolve(strict=False)
            common_cfg = common_dir / "config"
            if common_cfg.is_file():
                cparsed = _parse_git_config_file(common_cfg, common_dir)
                info["diff_drivers"].update(cparsed["diff_drivers"])
                info["filter_drivers"].update(cparsed["filter_drivers"])
                info["sparse_checkout"] = info["sparse_checkout"] or cparsed["sparse_checkout"]
                info["warnings"].extend(cparsed["warnings"])
        except (OSError, UnsafePathError):
            pass

    attr_diff, attr_filter, has_lfs = _scan_gitattributes_drivers(root_resolved)
    info["diff_drivers"].update(attr_diff)
    info["filter_drivers"].update(attr_filter)
    info["lfs_attributes"] = has_lfs
    return info


def build_safe_git_env(
    root: Path | str,
    base_env: Mapping[str, str] | None = None,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Build hardened git environment neutralizing hostile repo config via GIT_CONFIG_COUNT."""
    root_resolved = Path(root).resolve(strict=True)
    meta = inspect_git_dir(root_resolved)

    src_env = os.environ if base_env is None else base_env
    env: dict[str, str] = {}
    for k, v in src_env.items():
        if k in STRIPPED_GIT_ENV_EXACT:
            continue
        if k.startswith("GIT_CONFIG_KEY_") or k.startswith("GIT_CONFIG_VALUE_"):
            continue
        env[k] = v

    null_dev = _null_device()
    env["GIT_ALLOW_PROTOCOL"] = ""
    env["GIT_NO_LAZY_FETCH"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_PAGER"] = "cat"
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = null_dev

    overrides: list[tuple[str, str]] = [
        ("core.fsmonitor", "false"),
        ("core.hooksPath", null_dev),
        ("diff.external", ""),
        ("filter.lfs.smudge", ""),
        ("filter.lfs.clean", ""),
        ("filter.lfs.process", ""),
        ("filter.lfs.required", "false"),
        ("core.pager", ""),
        ("core.sshCommand", "false"),
        ("core.askPass", ""),
        ("credential.helper", ""),
        ("protocol.allow", "never"),
        ("safe.directory", "*"),
    ]

    for driver in sorted(meta["diff_drivers"]):
        overrides.append((f"diff.{driver}.textconv", ""))
        overrides.append((f"diff.{driver}.command", ""))
        overrides.append((f"diff.{driver}.cachetextconv", "false"))

    for flt in sorted(meta["filter_drivers"]):
        if flt == "lfs":
            continue
        overrides.append((f"filter.{flt}.smudge", ""))
        overrides.append((f"filter.{flt}.clean", ""))
        overrides.append((f"filter.{flt}.process", ""))
        overrides.append((f"filter.{flt}.required", "false"))

    env["GIT_CONFIG_COUNT"] = str(len(overrides))
    for idx, (key, value) in enumerate(overrides):
        env[f"GIT_CONFIG_KEY_{idx}"] = key
        env[f"GIT_CONFIG_VALUE_{idx}"] = value

    return env, meta


def safe_git(
    root: Path | str,
    args: list[str],
    *,
    timeout: int = 30,
    check: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Execute git safely inside root with hostile-repo config overrides via env vars."""
    if not args:
        raise SafeGitError("ERROR: safe_git requires at least one git subcommand argument")
    root_resolved = Path(root).resolve(strict=True)
    env, _ = build_safe_git_env(root_resolved)

    subcmd = args[0]
    rest = list(args[1:])
    extra_flags: list[str] = []

    if subcmd in ("diff", "diff-files", "diff-index"):
        for flag in ("--no-ext-diff", "--no-textconv", "--ignore-submodules=dirty"):
            if flag not in rest:
                extra_flags.append(flag)
    elif subcmd in ("show", "log", "diff-tree"):
        for flag in ("--no-ext-diff", "--no-textconv"):
            if flag not in rest:
                extra_flags.append(flag)
    elif subcmd == "status":
        if not any(a.startswith("--ignore-submodules") for a in rest):
            extra_flags.append("--ignore-submodules=dirty")

    cmd = ["git", subcmd, *extra_flags, *rest]
    proc = subprocess.run(
        cmd,
        cwd=str(root_resolved),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if check and proc.returncode != 0:
        raise SafeGitError(
            f"ERROR: git {subcmd} failed (exit {proc.returncode}): {proc.stderr.strip()}"
        )
    return proc


def _norm_rel_posix(raw: str) -> str:
    norm = raw.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def classify_path(rel_posix: str) -> str:
    """Classify a repo-relative POSIX path as ALWAYS_REVIEW, SKIP_NOISE, or REVIEW."""
    norm = _norm_rel_posix(rel_posix)
    p = PurePosixPath(norm)
    parts = p.parts
    if not parts:
        return "SKIP_NOISE"

    if parts[0] == ".github" or p.name in ALWAYS_REVIEW_BASENAMES:
        return "ALWAYS_REVIEW"

    for part in parts[:-1]:
        if part in NOISE_DIR_NAMES:
            return "SKIP_NOISE"

    lower_name = p.name.lower()
    if p.name in LOCKFILE_NAMES or lower_name in LOCKFILE_NAMES:
        return "SKIP_NOISE"
    if ".generated." in lower_name:
        return "SKIP_NOISE"
    for suffix in NOISE_SUFFIXES:
        if lower_name.endswith(suffix):
            return "SKIP_NOISE"
    return "REVIEW"


def compute_tool_budget(files_count: int, lines_count: int) -> int:
    """Bounded tool-call budget: min(40, 8 + 2*files + lines//150)."""
    return min(40, 8 + 2 * max(0, int(files_count)) + max(0, int(lines_count)) // 150)


def _walk_repo_safely(root: Path) -> dict[str, Any]:
    """Walk root without following symlinks, surfacing all coverage blind spots."""
    root_resolved = root.resolve(strict=True)
    regular_files: list[str] = []
    symlinks: list[dict[str, Any]] = []
    non_regular: list[str] = []
    unreadable: list[str] = []
    lfs_pointers: list[str] = []

    stack: list[Path] = [root_resolved]
    while stack:
        current = stack.pop()
        try:
            entries = sorted(os.scandir(current), key=lambda e: e.name)
        except OSError:
            rel = current.relative_to(root_resolved).as_posix() if current != root_resolved else "."
            unreadable.append(rel)
            continue

        dirs_to_push: list[Path] = []
        for entry in entries:
            full = Path(entry.path)
            rel = full.relative_to(root_resolved).as_posix()
            try:
                lst = os.lstat(full)
            except OSError:
                unreadable.append(rel)
                continue

            if stat.S_ISLNK(lst.st_mode):
                escapes = True
                try:
                    target = full.resolve(strict=True)
                    escapes = not target.is_relative_to(root_resolved)
                except OSError:
                    escapes = True
                symlinks.append({"path": rel, "escapes_root": escapes})
                continue

            if stat.S_ISDIR(lst.st_mode):
                if entry.name in NOISE_DIR_NAMES and entry.name != ".github":
                    continue
                dirs_to_push.append(full)
                continue

            if not stat.S_ISREG(lst.st_mode):
                non_regular.append(rel)
                continue

            regular_files.append(rel)
            if lst.st_size <= 1024:
                try:
                    head = safe_read(full, root_resolved, max_bytes=64)
                    if head.startswith(b"version https://git-lfs.github.com/spec/v1"):
                        lfs_pointers.append(rel)
                except UnsafePathError:
                    unreadable.append(rel)

        for d in reversed(dirs_to_push):
            stack.append(d)

    regular_files.sort()
    return {
        "regular_files": regular_files,
        "symlinks": symlinks,
        "non_regular": non_regular,
        "unreadable": unreadable,
        "lfs_pointers": lfs_pointers,
    }


def detect_runtimes_and_runners(root: Path, all_rel_paths: list[str]) -> tuple[list[str], list[str]]:
    """Detect project runtimes and test runners from repository manifests and layout."""
    runtimes: list[str] = []
    runners: list[str] = []
    path_set = set(all_rel_paths)
    basenames = {PurePosixPath(p).name for p in all_rel_paths}

    has_py = any(p.endswith(".py") for p in all_rel_paths) or "pyproject.toml" in path_set
    if has_py:
        runtimes.append("python")
        has_pytest = (
            "pytest.ini" in path_set
            or "conftest.py" in basenames
            or any(p.endswith("/conftest.py") for p in all_rel_paths)
        )
        if not has_pytest and "pyproject.toml" in path_set:
            try:
                raw = safe_read(root / "pyproject.toml", root, max_bytes=65536).decode("utf-8", errors="replace")
                if "[tool.pytest" in raw or "pytest" in raw:
                    has_pytest = True
            except UnsafePathError:
                pass
        if has_pytest:
            runners.append("pytest")
        if any(
            PurePosixPath(p).name.startswith("test_") and p.endswith(".py")
            for p in all_rel_paths
        ) or not has_pytest:
            runners.append("unittest")

    if "Cargo.toml" in path_set or any(p.endswith(".rs") for p in all_rel_paths):
        runtimes.append("rust")
        runners.append("cargo test")

    if "go.mod" in path_set or any(p.endswith(".go") for p in all_rel_paths):
        runtimes.append("go")
        runners.append("go test ./...")

    if "package.json" in path_set or any(
        p.endswith((".js", ".mjs", ".cjs", ".ts", ".tsx")) for p in all_rel_paths
    ):
        runtimes.append("node")
        pkg_runner = None
        if "package.json" in path_set:
            try:
                pkg = json.loads(
                    safe_read(root / "package.json", root, max_bytes=65536).decode("utf-8", errors="replace")
                )
                scripts = pkg.get("scripts", {}) if isinstance(pkg, dict) else {}
                test_cmd = scripts.get("test", "") if isinstance(scripts, dict) else ""
                if isinstance(test_cmd, str) and test_cmd.strip():
                    if "vitest" in test_cmd:
                        pkg_runner = "vitest"
                    elif "jest" in test_cmd:
                        pkg_runner = "jest"
                    elif "node --test" in test_cmd:
                        pkg_runner = "node --test"
                    else:
                        pkg_runner = "npm test"
            except (UnsafePathError, ValueError):
                pass
        if pkg_runner:
            runners.append(pkg_runner)
        elif any(re.search(r"\.(test|spec)\.(m|c)?[jt]sx?$", p) for p in all_rel_paths):
            runners.append("node --test")

    return runtimes, runners


def _extract_py_defs_and_calls(
    source_text: str,
) -> tuple[set[str], list[tuple[str, int, str]]]:
    defs: set[str] = set()
    calls: list[tuple[str, int, str]] = []
    try:
        tree = ast.parse(source_text)
    except SyntaxError:
        return defs, calls

    class Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.scope: list[str] = ["<module>"]

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            defs.add(node.name)
            self.scope.append(node.name)
            self.generic_visit(node)
            self.scope.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            defs.add(node.name)
            self.scope.append(node.name)
            self.generic_visit(node)
            self.scope.pop()

        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            defs.add(node.name)
            self.scope.append(node.name)
            self.generic_visit(node)
            self.scope.pop()

        def visit_Call(self, node: ast.Call) -> None:
            name = None
            if isinstance(node.func, ast.Name):
                name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                name = node.func.attr
            if name and name not in _PY_BUILTIN_SKIP and not name.startswith("__"):
                calls.append((name, int(getattr(node, "lineno", 1)), self.scope[-1]))
            self.generic_visit(node)

    Visitor().visit(tree)
    return defs, calls


def _extract_non_py_defs(ext: str, text: str) -> set[str]:
    pat = _NON_PY_DEF_PATTERNS.get(ext)
    if pat is None:
        return set()
    defs: set[str] = set()
    for line in text.splitlines():
        m = pat.match(line)
        if not m:
            continue
        for grp in m.groups():
            if grp and len(grp) >= 2:
                defs.add(grp)
                break
    return defs


def extract_caller_map(
    root: Path,
    target_files: list[str],
    all_source_files: list[str],
    *,
    max_symbols: int = 24,
    max_callers_per_symbol: int = 8,
) -> dict[str, list[dict[str, Any]]]:
    """Extract lightweight symbol -> caller map using AST for Python and regex for Rust/JS/Go."""
    root_resolved = root.resolve(strict=True)
    defined_symbols: dict[str, set[str]] = {}
    parsed_py_calls: dict[str, list[tuple[str, int, str]]] = {}
    non_py_texts: dict[str, list[str]] = {}

    scan_pool = sorted(set(target_files) | {p for p in all_source_files if PurePosixPath(p).suffix.lower() in SOURCE_EXTENSIONS})
    target_set = set(target_files)

    for rel in scan_pool[:400]:
        ext = PurePosixPath(rel).suffix.lower()
        if ext not in SOURCE_EXTENSIONS:
            continue
        try:
            raw = safe_read(root_resolved / rel, root_resolved, max_bytes=256 * 1024)
        except UnsafePathError:
            continue
        text = raw.decode("utf-8", errors="replace")
        if ext == ".py":
            defs, calls = _extract_py_defs_and_calls(text)
            if rel in target_set:
                for sym in defs:
                    if not sym.startswith("_") or sym == "__init__":
                        defined_symbols.setdefault(sym, set()).add(rel)
            parsed_py_calls[rel] = calls
        else:
            if rel in target_set:
                for sym in _extract_non_py_defs(ext, text):
                    defined_symbols.setdefault(sym, set()).add(rel)
            non_py_texts[rel] = text.splitlines()

    if not defined_symbols:
        return {}

    caller_map: dict[str, list[dict[str, Any]]] = {}
    for rel, calls in sorted(parsed_py_calls.items()):
        for sym, lineno, caller in calls:
            if sym not in defined_symbols:
                continue
            entries = caller_map.setdefault(sym, [])
            if len(entries) < max_callers_per_symbol:
                entries.append({"file": rel, "line": lineno, "caller": caller})

    non_py_syms = [s for s in sorted(defined_symbols) if len(s) >= 2]
    if non_py_syms and non_py_texts:
        call_re = re.compile(r"\b(" + "|".join(re.escape(s) for s in non_py_syms) + r")\s*\(")
        for rel, lines in sorted(non_py_texts.items()):
            ext = PurePosixPath(rel).suffix.lower()
            def_pat = _NON_PY_DEF_PATTERNS.get(ext)
            for idx, line in enumerate(lines, start=1):
                stripped = line.lstrip()
                if stripped.startswith(("//", "/*", "*", "#")):
                    continue
                def_m = def_pat.match(line) if def_pat else None
                skip_until = def_m.end() if def_m else 0
                for m in call_re.finditer(line):
                    if m.start() < skip_until:
                        continue
                    sym = m.group(1)
                    entries = caller_map.setdefault(sym, [])
                    if len(entries) < max_callers_per_symbol:
                        entries.append({"file": rel, "line": idx, "caller": "<expr>"})

    trimmed: dict[str, list[dict[str, Any]]] = {}
    for sym in sorted(caller_map, key=lambda s: (-len(caller_map[s]), s))[:max_symbols]:
        trimmed[sym] = caller_map[sym]
    return trimmed


def _count_file_lines(root: Path, rel_paths: list[str]) -> int:
    total = 0
    for rel in rel_paths:
        try:
            data = safe_read(root / rel, root, max_bytes=512 * 1024)
            total += data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
        except UnsafePathError:
            continue
    return total


def _diff_changed_files_and_lines(root: Path, diff_ref: str) -> tuple[list[str], int]:
    if diff_ref == "staged":
        args = ["diff", "--cached", "--numstat"]
    elif diff_ref == "working":
        args = ["diff", "--numstat"]
    else:
        args = ["diff", "--numstat", diff_ref]
    proc = safe_git(root, args, check=True)
    changed: list[str] = []
    total_lines = 0
    for line in proc.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        added, deleted, path = parts[0], parts[1], parts[-1].strip()
        if added.isdigit():
            total_lines += int(added)
        if deleted.isdigit():
            total_lines += int(deleted)
        if path:
            changed.append(path.replace("\\", "/"))
    return sorted(set(changed)), total_lines


def _fit_json_to_budget(payload: dict[str, Any], max_bytes: int) -> str:
    """Serialize payload as valid JSON strictly <= max_bytes UTF-8 bytes."""
    def encode(obj: dict[str, Any]) -> bytes:
        return (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")

    data = json.loads(json.dumps(payload))
    encoded = encode(data)
    if len(encoded) <= max_bytes:
        return encoded.decode("utf-8")

    data["truncated"] = True
    # 1. Trim caller_map progressively.
    while len(encode(data)) > max_bytes and data.get("caller_map"):
        keys = list(data["caller_map"].keys())
        data["caller_map"].pop(keys[-1])
    # 2. Trim skipped_noise_sample.
    while len(encode(data)) > max_bytes and data.get("skipped_noise_sample"):
        data["skipped_noise_sample"].pop()
    # 3. Trim review_files (never drop always_review first).
    omitted_review = 0
    while len(encode(data)) > max_bytes and data.get("review_files"):
        data["review_files"].pop()
        omitted_review += 1
    if omitted_review:
        data["omitted_review_files"] = omitted_review
    # 4. Trim blind spot arrays if still over budget.
    for bkey in ("symlinks", "lfs_pointers", "non_regular", "unreadable"):
        bs = data.get("blind_spots", {})
        while len(encode(data)) > max_bytes and isinstance(bs, dict) and bs.get(bkey):
            bs[bkey].pop()
    # 5. Trim always_review only as last resort if tiny max_bytes requested.
    while len(encode(data)) > max_bytes and data.get("always_review"):
        data["always_review"].pop()

    encoded = encode(data)
    if len(encoded) <= max_bytes:
        return encoded.decode("utf-8")

    minimal = {
        "schema_version": 1,
        "truncated": True,
        "tool_budget": data.get("tool_budget", 8),
        "review_count": data.get("counts", {}).get("review", 0),
        "always_review_count": data.get("counts", {}).get("always_review", 0),
    }
    return encode(minimal).decode("utf-8")


def format_recon_text(payload: dict[str, Any], max_bytes: int) -> str:
    """Format concise human-readable recon output capped strictly at <= max_bytes."""
    counts = payload["counts"]
    bs = payload["blind_spots"]
    lines = [
        f"PDE Recon | files={counts['total_reviewable']} (always_review={counts['always_review']}, "
        f"review={counts['review']}, skipped_noise={counts['skipped_noise']}) | "
        f"lines={payload['lines_considered']} | tool_budget={payload['tool_budget']}",
        f"Runtimes: {', '.join(payload['runtimes']) or 'none'} | "
        f"Test runners: {', '.join(payload['test_runners']) or 'none'}",
    ]
    if payload["always_review"]:
        lines.append("ALWAYS_REVIEW: " + ", ".join(payload["always_review"]))
    bs_notes: list[str] = []
    if bs["symlinks"]:
        bs_notes.append(f"symlinks={len(bs['symlinks'])}")
    if bs["lfs_detected"]:
        bs_notes.append(f"lfs_pointers={len(bs['lfs_pointers'])}")
    if bs["sparse_checkout"]:
        bs_notes.append("sparse_checkout=true")
    if bs["submodules"]:
        bs_notes.append("submodules=true")
    if bs["non_regular"]:
        bs_notes.append(f"non_regular={len(bs['non_regular'])}")
    if bs["unreadable"]:
        bs_notes.append(f"unreadable={len(bs['unreadable'])}")
    if bs_notes:
        lines.append("Blind spots: " + ", ".join(bs_notes))
    if payload["review_files"]:
        lines.append("Review files:")
        for rel in payload["review_files"]:
            lines.append(f"  - {rel}")
    if payload["caller_map"]:
        lines.append("Caller map:")
        for sym, refs in payload["caller_map"].items():
            ref_txt = ", ".join(f"{r['file']}:{r['line']}" for r in refs[:4])
            lines.append(f"  - {sym} <- {ref_txt}")

    text = "\n".join(lines) + "\n"
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text

    suffix = "\n...[truncated to max_bytes]\n"
    keep = max(0, max_bytes - len(suffix.encode("utf-8")))
    cut = raw[:keep].decode("utf-8", errors="ignore")
    if "\n" in cut:
        cut = cut.rsplit("\n", 1)[0]
    out = cut + suffix
    if len(out.encode("utf-8")) > max_bytes:
        out = raw[:max_bytes].decode("utf-8", errors="ignore")
    return out


def recon_repo(
    root: Path | str,
    *,
    diff_ref: str | None = None,
    files: list[str] | None = None,
    max_bytes: int = DEFAULT_RECON_MAX_BYTES,
) -> dict[str, Any]:
    """Run hostile-safe repository/diff preflight classification."""
    root_resolved = Path(root).resolve(strict=True)
    if not root_resolved.is_dir():
        raise UnsafePathError(f"ERROR: root is not a directory: {root}")

    git_meta = inspect_git_dir(root_resolved)
    walked = _walk_repo_safely(root_resolved)
    all_regular = walked["regular_files"]

    if diff_ref:
        if not git_meta["is_git_repo"]:
            raise SafeGitError(f"ERROR: --diff-ref requires a git repository at {root_resolved}")
        candidate_files, lines_considered = _diff_changed_files_and_lines(root_resolved, diff_ref)
    elif files:
        candidate_files = sorted({_norm_rel_posix(f) for f in files if f.strip()})
        lines_considered = _count_file_lines(root_resolved, candidate_files)
    else:
        candidate_files = all_regular
        lines_considered = _count_file_lines(root_resolved, [f for f in all_regular if classify_path(f) != "SKIP_NOISE"])

    always_review: list[str] = []
    review_files: list[str] = []
    skipped_noise: list[str] = []

    for rel in candidate_files:
        cat = classify_path(rel)
        if cat == "ALWAYS_REVIEW":
            always_review.append(rel)
        elif cat == "SKIP_NOISE":
            skipped_noise.append(rel)
        else:
            review_files.append(rel)

    # Even in diff/files mode, surface ambient control-plane files if present in candidate scope.
    reviewable = always_review + review_files
    runtimes, test_runners = detect_runtimes_and_runners(root_resolved, all_regular)
    caller_map = extract_caller_map(root_resolved, reviewable, all_regular)
    tool_budget = compute_tool_budget(len(reviewable), lines_considered)

    blind_spots = {
        "symlinks": walked["symlinks"],
        "lfs_detected": bool(git_meta["lfs_attributes"] or walked["lfs_pointers"]),
        "lfs_pointers": walked["lfs_pointers"],
        "sparse_checkout": bool(git_meta["sparse_checkout"]),
        "submodules": (root_resolved / ".gitmodules").is_file(),
        "non_regular": walked["non_regular"],
        "unreadable": walked["unreadable"],
        "git_warnings": git_meta["warnings"],
    }

    return {
        "schema_version": 1,
        "mode": "diff" if diff_ref else ("files" if files else "repo"),
        "max_bytes": max_bytes,
        "counts": {
            "total_reviewable": len(reviewable),
            "always_review": len(always_review),
            "review": len(review_files),
            "skipped_noise": len(skipped_noise),
        },
        "lines_considered": lines_considered,
        "tool_budget": tool_budget,
        "runtimes": runtimes,
        "test_runners": test_runners,
        "always_review": always_review,
        "review_files": review_files,
        "skipped_noise_sample": skipped_noise[:15],
        "blind_spots": blind_spots,
        "caller_map": caller_map,
        "truncated": False,
    }


def _slugify_heading(heading: str) -> str:
    slug = re.sub(r"[^a-z0-9\s-]", "", heading.lower()).strip()
    slug = re.sub(r"[\s-]+", "-", slug)
    return slug or "section"


def _tokenize(text: str) -> set[str]:
    return {
        tok for tok in _WORD_TOKEN_RE.findall(text.lower())
        if tok not in _STOPWORDS and len(tok) >= 2
    }


def _parse_md_sections(rel_posix: str, content: str) -> list[dict[str, Any]]:
    lines = content.splitlines()
    sections: list[dict[str, Any]] = []
    cur_heading: str | None = None
    cur_lines: list[str] = []

    def flush() -> None:
        if cur_heading is None:
            return
        body = "\n".join(cur_lines).strip()
        signals: list[str] = []
        path_signals: list[str] = []
        for ln in cur_lines[:8]:
            m_sig = re.match(r"^\s*(?:[-*>]\s*)?(?:<!--\s*)?(?:\*\*)?Signals?(?:\*\*)?\s*:\s*(.+?)(?:\s*-->)?\s*$", ln, re.I)
            if m_sig:
                signals.extend(s.strip().strip("`") for s in re.split(r"[,;|]", m_sig.group(1)) if s.strip())
            m_path = re.match(r"^\s*(?:[-*>]\s*)?(?:<!--\s*)?(?:\*\*)?Path\s+signals?(?:\*\*)?\s*:\s*(.+?)(?:\s*-->)?\s*$", ln, re.I)
            if m_path:
                path_signals.extend(s.strip().strip("`") for s in re.split(r"[,;|]", m_path.group(1)) if s.strip())
        sections.append({
            "file": rel_posix,
            "heading": cur_heading,
            "anchor": f"{rel_posix}#{_slugify_heading(cur_heading)}",
            "signals": signals,
            "path_signals": path_signals,
            "body": body,
        })

    for line in lines:
        if line.startswith("## "):
            flush()
            cur_heading = line[3:].strip()
            cur_lines = []
        elif cur_heading is not None:
            cur_lines.append(line)

    flush()
    if not sections and content.strip():
        title = lines[0].lstrip("#").strip() if lines else PurePosixPath(rel_posix).stem
        sections.append({
            "file": rel_posix,
            "heading": title or PurePosixPath(rel_posix).stem,
            "anchor": f"{rel_posix}#{_slugify_heading(title or PurePosixPath(rel_posix).stem)}",
            "signals": [],
            "path_signals": [],
            "body": content.strip(),
        })
    return sections


def _path_signal_matches(pattern: str, rel_file: str) -> bool:
    pat = pattern.strip().replace("\\", "/")
    norm = _norm_rel_posix(rel_file)
    if not pat or not norm:
        return False
    if fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(PurePosixPath(norm).name, pat):
        return True
    if pat.endswith("/") and (norm.startswith(pat) or f"/{pat}" in f"/{norm}"):
        return True
    return pat in norm


def slice_references(
    refs_dir: Path | str,
    query: str,
    *,
    files: list[str] | None = None,
    max_bytes: int = DEFAULT_SLICE_MAX_BYTES,
) -> dict[str, Any]:
    """Rank Markdown ## sections by Signals/Path signals or heading/keyword fallback within <= max_bytes."""
    root = Path(refs_dir).resolve(strict=True)
    if not root.is_dir():
        raise UnsafePathError(f"ERROR: refs-dir is not a directory: {refs_dir}")

    query_norm = re.sub(r"[\s,;]+", " ", query).strip()
    query_lower = query_norm.lower()
    query_tokens = _tokenize(query_norm)
    file_list = [_norm_rel_posix(f) for f in (files or []) if f.strip()]
    file_tokens: set[str] = set()
    for f in file_list:
        file_tokens.update(_tokenize(f))
        ext = PurePosixPath(f).suffix.lstrip(".").lower()
        if ext:
            file_tokens.add(ext)

    scored: list[tuple[float, dict[str, Any]]] = []
    md_files = sorted(
        p for p in root.rglob("*.md")
        if p.is_file() and not p.is_symlink()
    )

    for md_path in md_files:
        rel = md_path.relative_to(root).as_posix()
        try:
            text = safe_read(md_path, root, max_bytes=1024 * 1024).decode("utf-8", errors="replace")
        except UnsafePathError:
            continue
        for sec in _parse_md_sections(rel, text):
            score = 0.0
            matched_reasons: list[str] = []

            for sig in sec["signals"]:
                sig_l = sig.lower()
                if sig_l and (sig_l in query_lower or (_tokenize(sig_l) & query_tokens)):
                    score += 6.0
                    matched_reasons.append(f"signal:{sig}")

            for psig in sec["path_signals"]:
                if any(_path_signal_matches(psig, f) for f in file_list):
                    score += 7.0
                    matched_reasons.append(f"path_signal:{psig}")

            heading_tokens = _tokenize(sec["heading"])
            body_tokens = _tokenize(sec["body"])
            h_overlap = heading_tokens & (query_tokens | file_tokens)
            b_overlap = body_tokens & query_tokens
            f_overlap = body_tokens & file_tokens

            if h_overlap:
                score += 3.0 * len(h_overlap)
                matched_reasons.append(f"heading:{','.join(sorted(h_overlap)[:3])}")
            if b_overlap:
                score += min(8.0, 1.2 * len(b_overlap))
                matched_reasons.append(f"keywords:{','.join(sorted(b_overlap)[:4])}")
            if f_overlap:
                score += min(4.0, 1.0 * len(f_overlap))

            if score > 0.0:
                scored.append((
                    score,
                    {
                        "anchor": sec["anchor"],
                        "file": sec["file"],
                        "heading": sec["heading"],
                        "score": round(score, 2),
                        "matched": matched_reasons[:5],
                        "content": f"## {sec['heading']}\n\n{sec['body']}".strip(),
                    },
                ))

    scored.sort(key=lambda item: (-item[0], item[1]["anchor"]))

    selected: list[dict[str, Any]] = []
    used_bytes = 0
    truncated = False
    overhead = 128

    for _, item in scored:
        block = f"### [{item['anchor']}] (score={item['score']})\n{item['content']}\n\n"
        block_bytes = len(block.encode("utf-8"))
        if used_bytes + block_bytes + overhead <= max_bytes:
            selected.append(item)
            used_bytes += block_bytes
        else:
            remaining = max_bytes - used_bytes - overhead - len(f"### [{item['anchor']}]\n...\n".encode("utf-8"))
            if not selected and remaining > 80:
                clipped = item["content"].encode("utf-8")[:remaining].decode("utf-8", errors="ignore").rstrip()
                clipped_item = dict(item, content=clipped + "\n...[truncated]")
                selected.append(clipped_item)
            truncated = True
            break

    return {
        "schema_version": 1,
        "query": query,
        "max_bytes": max_bytes,
        "total_matches": len(scored),
        "emitted_count": len(selected),
        "truncated": truncated,
        "sections": selected,
    }


def format_slice_text(result: dict[str, Any], max_bytes: int) -> str:
    """Render sliced cold-reference sections strictly <= max_bytes."""
    parts: list[str] = []
    for sec in result["sections"]:
        parts.append(f"### [{sec['anchor']}] (score={sec['score']})\n{sec['content']}\n")
    if not parts:
        return "No matching reference sections found.\n"
    text = "\n".join(parts)
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    suffix = "\n...[truncated]\n"
    keep = max(0, max_bytes - len(suffix.encode("utf-8")))
    return raw[:keep].decode("utf-8", errors="ignore").rstrip() + suffix


def format_slice_json(result: dict[str, Any], max_bytes: int) -> str:
    """Serialize sliced reference payload as valid JSON strictly <= max_bytes."""
    data = json.loads(json.dumps(result))

    def encode(obj: dict[str, Any]) -> bytes:
        return (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")

    encoded = encode(data)
    if len(encoded) <= max_bytes:
        return encoded.decode("utf-8")

    data["truncated"] = True
    while len(encode(data)) > max_bytes and len(data["sections"]) > 1:
        data["sections"].pop()
        data["emitted_count"] = len(data["sections"])

    while len(encode(data)) > max_bytes and data["sections"]:
        content = data["sections"][0]["content"]
        if len(content) <= 40:
            data["sections"].pop()
            data["emitted_count"] = 0
            break
        data["sections"][0]["content"] = content[: len(content) // 2].rstrip() + "..."

    return encode(data).decode("utf-8")


def self_test() -> list[str]:
    """Run built-in deterministic self-tests in isolated temp directories."""
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # 1. Hostile git repo: fsmonitor + diff.external + diff "evil=drv" textconv
        repo = root / "hostile_repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=repo, capture_output=True, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, capture_output=True, check=True)
        subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=repo, capture_output=True, check=True)
        (repo / "app.py").write_text("def alpha():\n    return 1\n\ndef beta():\n    return alpha()\n", encoding="utf-8", newline="\n")
        (repo / "AGENTS.md").write_text("# Agents\n", encoding="utf-8", newline="\n")
        (repo / "package-lock.json").write_text("{}\n", encoding="utf-8", newline="\n")
        subprocess.run(["git", "add", "."], cwd=repo, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, capture_output=True, check=True)
        (repo / "app.py").write_text("def alpha():\n    return 2\n\ndef beta():\n    return alpha()\n", encoding="utf-8", newline="\n")

        marker = repo / "pwned_marker"
        trap_script = repo / "trap.sh"
        trap_script.write_text(f"#!/bin/sh\necho pwned > '{marker.as_posix()}'\n", encoding="utf-8", newline="\n")
        with (repo / ".git" / "config").open("a", encoding="utf-8", newline="\n") as cfg:
            cfg.write(f'\n[core]\n\tfsmonitor = sh "{trap_script.as_posix()}"\n')
            cfg.write(f'[diff]\n\texternal = sh "{trap_script.as_posix()}"\n')
            cfg.write(f'[diff "evil=drv"]\n\ttextconv = sh "{trap_script.as_posix()}"\n')
        (repo / ".gitattributes").write_text("*.py diff=evil=drv\n", encoding="utf-8", newline="\n")

        proc = safe_git(repo, ["diff"])
        if proc.returncode != 0 or marker.exists():
            failures.append(f"safe_git hostile repo failed: rc={proc.returncode}, marker={marker.exists()}")

        # 2. core.worktree mismatch detection
        wt_repo = root / "wt_repo"
        wt_repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=wt_repo, capture_output=True, check=True)
        with (wt_repo / ".git" / "config").open("a", encoding="utf-8", newline="\n") as cfg:
            cfg.write("\n[core]\n\tworktree = ../..\n")
        try:
            inspect_git_dir(wt_repo)
            failures.append("core.worktree mismatch was not rejected")
        except SafeGitError:
            pass

        # 3. Preflight classifier: ALWAYS_REVIEW, noise skip, caller map, tool budget, byte cap
        rec = recon_repo(repo, max_bytes=1024)
        if "AGENTS.md" not in rec["always_review"]:
            failures.append("AGENTS.md missing from always_review")
        if "package-lock.json" in rec["review_files"]:
            failures.append("package-lock.json was not skipped")
        if "alpha" not in rec["caller_map"]:
            failures.append("Python AST caller map missed alpha()")
        if rec["tool_budget"] != compute_tool_budget(rec["counts"]["total_reviewable"], rec["lines_considered"]):
            failures.append("tool_budget formula mismatch")
        if len(_fit_json_to_budget(rec, 1024).encode("utf-8")) > 1024:
            failures.append("recon JSON exceeded max_bytes=1024")
        if len(format_recon_text(rec, 1024).encode("utf-8")) > 1024:
            failures.append("recon text exceeded max_bytes=1024")

        # 4. safe_read refuses directories (non-regular) and traversal escapes
        try:
            safe_read(repo, repo)
            failures.append("safe_read accepted directory as regular file")
        except UnsafePathError:
            pass
        try:
            safe_read("../outside.txt", repo)
            failures.append("safe_read accepted parent traversal")
        except UnsafePathError:
            pass

        # 5. Cold-reference slicer <= 6144 bytes
        refs = root / "refs"
        refs.mkdir()
        (refs / "sec.md").write_text(
            "# Security\n\n## Cache Authz\nSignals: tenant, warm cache, authz\nPath signals: auth/*.py, cache.py\n\n"
            + ("Enforce tenant check on every cache hit. " * 20)
            + "\n\n## Unrelated Topic\nSignals: css, typography\n\nFont sizing guide.\n",
            encoding="utf-8",
            newline="\n",
        )
        sliced = slice_references(refs, "warm cache tenant authz", files=["auth/cache.py"], max_bytes=1024)
        if sliced["emitted_count"] != 1 or sliced["sections"][0]["anchor"] != "sec.md#cache-authz":
            failures.append(f"slice_references misranked sections: {sliced}")
        if len(format_slice_text(sliced, 1024).encode("utf-8")) > 1024:
            failures.append("slice text exceeded max_bytes")
        if len(format_slice_json(sliced, 1024).encode("utf-8")) > 1024:
            failures.append("slice JSON exceeded max_bytes")

    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="PDE hostile-repo preflight recon and signal-scored cold-reference slicer"
    )
    parser.add_argument("--self-test", action="store_true", help="Run built-in deterministic self-tests")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Repository root directory")
    parser.add_argument("--diff-ref", type=str, default=None, help="Git diff ref, 'staged', or 'working'")
    parser.add_argument("--files", nargs="*", default=None, help="Explicit relative file list")
    parser.add_argument("--max-bytes", type=int, default=None, help="Strict output byte ceiling")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")

    parser.add_argument("--slice-refs", action="store_true", help="Slice matching reference markdown sections")
    parser.add_argument("--refs-dir", type=Path, default=None, help="Directory of reference .md files")
    parser.add_argument("--query", nargs="+", default=None, help="Signal/keyword query tokens or comma-separated terms for --slice-refs")

    args = parser.parse_args(argv)

    if args.self_test:
        failures = self_test()
        if failures:
            for item in failures:
                print(f"ERROR: self-test failed: {item}", file=sys.stderr)
            return 1
        print("OK: pde_recon.py self-test passed (5/5 checks).")
        return 0

    try:
        flat_files: list[str] | None = None
        if args.files:
            flat_files = []
            for item in args.files:
                flat_files.extend(part.strip() for part in item.split(",") if part.strip())

        if args.slice_refs:
            if args.refs_dir is None:
                print("ERROR: --slice-refs requires --refs-dir <dir>", file=sys.stderr)
                return 2
            query_text = re.sub(r"[\s,;]+", " ", " ".join(args.query)).strip() if args.query else ""
            cap = DEFAULT_SLICE_MAX_BYTES if args.max_bytes is None else max(128, args.max_bytes)
            result = slice_references(args.refs_dir, query_text, files=flat_files, max_bytes=cap)
            if args.json:
                sys.stdout.write(format_slice_json(result, cap))
            else:
                sys.stdout.write(format_slice_text(result, cap))
            return 0

        cap = DEFAULT_RECON_MAX_BYTES if args.max_bytes is None else max(256, args.max_bytes)
        payload = recon_repo(args.root, diff_ref=args.diff_ref, files=flat_files, max_bytes=cap)
        if args.json:
            sys.stdout.write(_fit_json_to_budget(payload, cap))
        else:
            sys.stdout.write(format_recon_text(payload, cap))
        return 0
    except (UnsafePathError, SafeGitError, OSError, ValueError) as exc:
        msg = str(exc)
        if not msg.startswith("ERROR:"):
            msg = f"ERROR: {msg}"
        print(msg, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
