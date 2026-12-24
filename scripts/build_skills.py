import argparse
import json
import re
import sys
import zipfile
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = REPO_ROOT / "skills"
ROUTER_SKILL = "proof-driven-engineering"
SOURCE = SKILLS_DIR / ROUTER_SKILL

SPECIALIST_SKILLS = (
    "pde-research",
    "pde-design",
    "pde-plan",
    "pde-implement",
    "pde-diagnose",
    "pde-test",
    "pde-review",
    "pde-optimize",
    "pde-systems",
    "pde-security",
    "pde-ui",
    "pde-migrate",
    "pde-operate",
    "pde-release",
    "pde-verify",
    "pde-check-skill",
)
ALL_SKILLS = (ROUTER_SKILL, *SPECIALIST_SKILLS)

SKILL_SCRIPTS: dict[str, tuple[str, ...]] = {
    ROUTER_SKILL: (
        "task_contract.py",
        "check_evidence.py",
        "compare_bench.py",
        "pde_recon.py",
        "pde_audit.py",
        "pde_check_skill.py",
    ),
    "pde-optimize": ("compare_bench.py",),
    "pde-systems": ("compare_bench.py",),
    "pde-verify": ("task_contract.py", "check_evidence.py"),
    "pde-review": ("pde_recon.py", "pde_audit.py"),
    "pde-security": ("pde_recon.py", "pde_audit.py"),
    "pde-check-skill": ("pde_check_skill.py",),
}

ANTIGRAVITY_ALLOWED_FIELDS = frozenset(
    {
        "name",
        "displayName",
        "version",
        "description",
        "logo",
        "suggestedPrompts",
        "author",
        "homepage",
        "repository",
        "disabled",
    }
)
EXPECTED_PLUGIN_VERSION = "3.0.0"
ZIP_FIXED_TIME = (2026, 1, 1, 0, 0, 0)


def _read_regular_file(path: Path, label: str) -> bytes:
    resolved = path.resolve(strict=True)
    if resolved != path or not path.is_file():
        raise ValueError(f"Expected a regular distribution file: {label}")
    return path.read_bytes()


def _skill_own_files(skill_name: str, skills_dir: Path = SKILLS_DIR) -> dict[str, bytes]:
    skill_dir = (skills_dir / skill_name).resolve()
    if not skill_dir.is_dir():
        raise ValueError(f"Missing skill directory: {skill_name}")
    files: dict[str, bytes] = {}
    for rel in ("SKILL.md", "agents/openai.yaml"):
        files[rel] = _read_regular_file(skill_dir / rel, f"{skill_name}/{rel}")

    if skill_name == ROUTER_SKILL:
        main_text = files["SKILL.md"].decode("utf-8")
        ref_paths = sorted(set(re.findall(r"\]\((references/[\w./-]+\.md)\)", main_text)))
        if not ref_paths and (skill_dir / "references/task-contract.md").is_file():
            ref_paths = ["references/task-contract.md"]
        for rel in ref_paths:
            files[rel] = _read_regular_file(skill_dir / rel, f"{skill_name}/{rel}")
    else:
        refs_dir = skill_dir / "references"
        if refs_dir.exists():
            if refs_dir.resolve(strict=True) != refs_dir or not refs_dir.is_dir():
                raise ValueError(f"Expected regular references directory in {skill_name}")
            for item in sorted(refs_dir.rglob("*.md")):
                rel = item.relative_to(skill_dir).as_posix()
                files[rel] = _read_regular_file(item, f"{skill_name}/{rel}")

    scripts_root = (skills_dir / ROUTER_SKILL / "scripts").resolve()
    for script_name in SKILL_SCRIPTS.get(skill_name, ()):
        rel = f"scripts/{script_name}"
        files[rel] = _read_regular_file(scripts_root / script_name, f"{ROUTER_SKILL}/{rel}")

    return dict(sorted(files.items()))


def resources(skills_dir: Path = SKILLS_DIR) -> dict[str, bytes]:
    """Build the standalone proof-driven-engineering router payload with bundled specialists."""
    files = _skill_own_files(ROUTER_SKILL, skills_dir=skills_dir)
    for spec_name in SPECIALIST_SKILLS:
        spec_dir = (skills_dir / spec_name).resolve()
        if not spec_dir.is_dir():
            raise ValueError(f"Missing canonical specialist skill: {spec_name}")
        spec_skill_bytes = _read_regular_file(spec_dir / "SKILL.md", f"{spec_name}/SKILL.md")
        spec_skill_text = spec_skill_bytes.decode("utf-8")
        refs_dir = spec_dir / "references"
        has_refs = False
        if refs_dir.exists():
            if refs_dir.resolve(strict=True) != refs_dir or not refs_dir.is_dir():
                raise ValueError(f"Expected regular references directory in {spec_name}")
            for item in sorted(refs_dir.rglob("*.md")):
                rel_in_refs = item.relative_to(refs_dir).as_posix()
                bundled_ref = f"references/specialists/{spec_name}/{rel_in_refs}"
                files[bundled_ref] = _read_regular_file(item, f"{spec_name}/references/{rel_in_refs}")
                has_refs = True
        if has_refs:
            spec_skill_text = spec_skill_text.replace("](references/", f"]({spec_name}/")
        files[f"references/specialists/{spec_name}.md"] = spec_skill_text.encode("utf-8")
    return dict(sorted(files.items()))


def suite_resources(skills_dir: Path = SKILLS_DIR) -> dict[str, dict[str, bytes]]:
    """Build all 16 clean skills for --split / --suite exports (zero duplicate bloat)."""
    return {name: _skill_own_files(name, skills_dir=skills_dir) for name in ALL_SKILLS}


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    out: dict[str, object] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"Duplicate JSON key: {key}")
        out[key] = value
    return out


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"Nonstandard JSON constant: {value}")


def _load_strict_json(path: Path) -> object:
    with path.open(encoding="utf-8") as stream:
        return json.load(
            stream,
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
        )


def check_plugins(repo_root: Path = REPO_ROOT) -> list[str]:
    errors: list[str] = []
    root = repo_root.resolve()

    manifest_paths = {
        "antigravity": root / ".antigravity-plugin/plugin.json",
        "claude": root / ".claude-plugin/plugin.json",
        "marketplace": root / ".claude-plugin/marketplace.json",
        "codex": root / ".codex-plugin/plugin.json",
        "cursor": root / ".cursor-plugin/plugin.json",
        "hooks": root / "hooks/hooks.json",
        "hooks_cursor": root / "hooks/hooks-cursor.json",
    }

    parsed: dict[str, dict[str, object]] = {}
    for label, path in manifest_paths.items():
        if not path.is_file():
            errors.append(f"Missing {label} manifest: {path.relative_to(root).as_posix()}")
            continue
        try:
            data = _load_strict_json(path)
        except (OSError, ValueError) as exc:
            errors.append(f"Invalid JSON in {path.relative_to(root).as_posix()}: {exc}")
            continue
        if not isinstance(data, dict):
            errors.append(f"Expected JSON object in {path.relative_to(root).as_posix()}")
            continue
        parsed[label] = data

    # Check router SKILL.md version alignment when present.
    expected_version = EXPECTED_PLUGIN_VERSION
    router_skill = root / "skills" / ROUTER_SKILL / "SKILL.md"
    if router_skill.is_file():
        m = re.search(r'^\s*version:\s*"?([0-9]+\.[0-9]+\.[0-9]+)"?\s*$', router_skill.read_text("utf-8"), re.M)
        if m:
            expected_version = m.group(1)

    if "antigravity" in parsed:
        ag = parsed["antigravity"]
        extra = set(ag.keys()) - ANTIGRAVITY_ALLOWED_FIELDS
        if extra:
            errors.append(f".antigravity-plugin/plugin.json has unsupported fields: {', '.join(sorted(extra))}")
        if ag.get("name") != ROUTER_SKILL:
            errors.append(".antigravity-plugin/plugin.json name must be proof-driven-engineering")
        if ag.get("version") != expected_version:
            errors.append(f".antigravity-plugin/plugin.json version must be {expected_version}")
        if not isinstance(ag.get("description"), str) or not ag["description"].strip():
            errors.append(".antigravity-plugin/plugin.json requires nonempty description")
        prompts = ag.get("suggestedPrompts")
        if prompts is not None:
            if (
                not isinstance(prompts, list)
                or not (1 <= len(prompts) <= 3)
                or any(not isinstance(p, str) or not p.strip() for p in prompts)
            ):
                errors.append(".antigravity-plugin/plugin.json suggestedPrompts must be 1-3 nonempty strings")
        logo = ag.get("logo")
        if logo is not None:
            if not isinstance(logo, str) or not (root / logo).is_file():
                errors.append(".antigravity-plugin/plugin.json logo path does not exist")

    if "claude" in parsed:
        cl = parsed["claude"]
        if cl.get("name") != ROUTER_SKILL:
            errors.append(".claude-plugin/plugin.json name must be proof-driven-engineering")
        if cl.get("version") != expected_version:
            errors.append(f".claude-plugin/plugin.json version must be {expected_version}")
        if cl.get("license") != "MIT":
            errors.append(".claude-plugin/plugin.json license must be MIT")

    if "marketplace" in parsed:
        mp = parsed["marketplace"]
        plugins = mp.get("plugins")
        if not isinstance(plugins, list) or not plugins:
            errors.append(".claude-plugin/marketplace.json requires nonempty plugins array")
        else:
            matches = [p for p in plugins if isinstance(p, dict) and p.get("name") == ROUTER_SKILL]
            if not matches:
                errors.append(".claude-plugin/marketplace.json missing proof-driven-engineering entry")
            else:
                entry = matches[0]
                if entry.get("version") != expected_version:
                    errors.append(f".claude-plugin/marketplace.json plugin version must be {expected_version}")
                if entry.get("source") != "./":
                    errors.append(".claude-plugin/marketplace.json plugin source must be './'")

    if "codex" in parsed:
        cx = parsed["codex"]
        if cx.get("name") != ROUTER_SKILL:
            errors.append(".codex-plugin/plugin.json name must be proof-driven-engineering")
        if cx.get("version") != expected_version:
            errors.append(f".codex-plugin/plugin.json version must be {expected_version}")
        skills_rel = cx.get("skills")
        if not isinstance(skills_rel, str) or not (root / skills_rel).is_dir():
            errors.append(".codex-plugin/plugin.json skills path must resolve to an existing directory")
        iface = cx.get("interface")
        if not isinstance(iface, dict) or not iface.get("displayName") or not iface.get("shortDescription"):
            errors.append(".codex-plugin/plugin.json requires interface.displayName and interface.shortDescription")

    if "cursor" in parsed:
        cu = parsed["cursor"]
        if cu.get("name") != ROUTER_SKILL:
            errors.append(".cursor-plugin/plugin.json name must be proof-driven-engineering")
        if cu.get("version") != expected_version:
            errors.append(f".cursor-plugin/plugin.json version must be {expected_version}")
        skills_rel = cu.get("skills")
        if not isinstance(skills_rel, str) or not (root / skills_rel).is_dir():
            errors.append(".cursor-plugin/plugin.json skills path must resolve to an existing directory")
        hooks_rel = cu.get("hooks")
        if hooks_rel != "./hooks/hooks-cursor.json" or not (root / hooks_rel).is_file():
            errors.append(".cursor-plugin/plugin.json hooks path must point to existing './hooks/hooks-cursor.json'")

    if "hooks_cursor" in parsed:
        hc = parsed["hooks_cursor"]
        if hc.get("version") != 1:
            errors.append("hooks/hooks-cursor.json must declare integer version 1")
        hc_map = hc.get("hooks")
        if not isinstance(hc_map, dict):
            errors.append("hooks/hooks-cursor.json requires top-level 'hooks' object")
        else:
            for event_name, expected_script in (
                ("sessionStart", "session-start"),
                ("preCompact", "pre-compact"),
                ("beforeShellExecution", "pre-tool-guard"),
                ("afterShellExecution", "post-tool-compact"),
            ):
                entries = hc_map.get(event_name)
                if not isinstance(entries, list) or not entries:
                    errors.append(f"hooks/hooks-cursor.json missing {event_name} hook definition")
                    continue
                commands = [
                    e.get("command") for e in entries if isinstance(e, dict) and isinstance(e.get("command"), str)
                ]
                if not any("./hooks/run-hook.cmd" in cmd and expected_script in cmd for cmd in commands):
                    errors.append(
                        f"hooks/hooks-cursor.json {event_name} must invoke ./hooks/run-hook.cmd {expected_script}"
                    )

    if "hooks" in parsed:
        hooks_map = parsed["hooks"].get("hooks")
        if not isinstance(hooks_map, dict):
            errors.append("hooks/hooks.json requires top-level 'hooks' object")
        else:
            for event_name, expected_script in (
                ("SessionStart", "session-start"),
                ("PreCompact", "pre-compact"),
                ("PreToolUse", "pre-tool-guard"),
                ("PostToolUse", "post-tool-compact"),
            ):
                entries = hooks_map.get(event_name)
                if not isinstance(entries, list) or not entries:
                    errors.append(f"hooks/hooks.json missing {event_name} hook definition")
                    continue
                commands = []
                for entry in entries:
                    if isinstance(entry, dict) and isinstance(entry.get("hooks"), list):
                        for h in entry["hooks"]:
                            if isinstance(h, dict) and isinstance(h.get("command"), str):
                                commands.append(h["command"])
                if not any("run-hook.cmd" in cmd and expected_script in cmd for cmd in commands):
                    errors.append(
                        f"hooks/hooks.json {event_name} must invoke run-hook.cmd {expected_script}"
                    )
            for event_name, entries in hooks_map.items():
                if not isinstance(entries, list):
                    continue
                for idx, entry in enumerate(entries):
                    if not isinstance(entry, dict) or not isinstance(entry.get("hooks"), list):
                        continue
                    for h_idx, h in enumerate(entry["hooks"]):
                        if isinstance(h, dict) and h.get("type") == "command":
                            if h.get("shell") not in ("bash", "powershell"):
                                errors.append(
                                    f"hooks/hooks.json {event_name}[{idx}].hooks[{h_idx}] invalid shell={h.get('shell')!r}; "
                                    "must be 'bash' or 'powershell'"
                                )

    for rel in (
        "hooks/session-start",
        "hooks/pre-compact",
        "hooks/pre-tool-guard",
        "hooks/post-tool-compact",
        "hooks/run-hook.cmd",
    ):
        path = root / rel
        if not path.is_file():
            errors.append(f"Missing hook script: {rel}")
            continue
        raw = path.read_bytes()
        if b"\r\n" in raw:
            errors.append(f"Hook script must use LF line endings (found CRLF): {rel}")
        if rel != "hooks/run-hook.cmd" and not raw.startswith(b"#!/bin/sh\n"):
            errors.append(f"POSIX hook must start with '#!/bin/sh': {rel}")

    skills_root = root / "skills"
    if skills_root.is_dir():
        for forbidden_name in ("AGENTS.md", "CLAUDE.md", "GEMINI.md"):
            for hit in sorted(skills_root.rglob(forbidden_name)):
                errors.append(f"Forbidden nested agent file inside skills/: {hit.relative_to(root).as_posix()}")

    return errors


def export(destination: Path, name: str, files: dict[str, bytes], archive: bool) -> None:
    if archive:
        with zipfile.ZipFile(destination / f"{name}.zip", "x") as bundle:
            for path, data in sorted(files.items()):
                entry = zipfile.ZipInfo(f"{name}/{path}", date_time=ZIP_FIXED_TIME)
                entry.external_attr = 0o100644 << 16
                bundle.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
    else:
        folder = destination / name
        folder.mkdir()
        for path, data in sorted(files.items()):
            target = folder / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(data)
    print(f"{name}: {len(files)} files")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build clean portable PDE 3.0 skill packages (standalone router or 17-skill suite)"
    )
    parser.add_argument("destination", type=Path, nargs="?")
    parser.add_argument(
        "--split",
        "--suite",
        dest="split",
        action="store_true",
        help="Export all 17 clean skills (proof-driven-engineering + 16 pde-* specialists)",
    )
    parser.add_argument("--zip", action="store_true", help="Write one archive per skill")
    parser.add_argument(
        "--check-plugins",
        action="store_true",
        help="Validate all multi-host plugin manifests and lifecycle hooks",
    )
    args = parser.parse_args()

    if args.check_plugins:
        plugin_errors = check_plugins(REPO_ROOT)
        if plugin_errors:
            for err in plugin_errors:
                print(f"Plugin check failed: {err}", file=sys.stderr)
            return 1
        print("Plugin manifests and hooks validated (5 manifests, 7 hook files).")
        if args.destination is None:
            return 0

    if args.destination is None:
        print("Package build failed: destination directory is required unless --check-plugins is used alone", file=sys.stderr)
        return 1

    try:
        resolved_dest = args.destination.resolve()
        if resolved_dest.is_relative_to(SKILLS_DIR.resolve()):
            raise ValueError("Choose a destination outside the skills source directory")
        if args.split:
            outputs = list(suite_resources().items())
        else:
            outputs = [(ROUTER_SKILL, resources())]
        args.destination.mkdir(parents=True)
        for name, payload in outputs:
            export(args.destination, name, payload, args.zip)
    except (OSError, ValueError) as exc:
        print(f"Package build failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
