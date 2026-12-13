import argparse
import hashlib
import json
import stat
import sys
import uuid
from pathlib import Path

from build_skills import ROUTER_SKILL, SOURCE, export, resources, suite_resources


HOSTS = {"antigravity": ".gemini/config/skills", "codex": ".agents/skills"}
KNOWN_PREVIOUS_ROUTER_DIGESTS = {
    "0.6.0": "c898bc3479a2700b2ec784fabdccac5f67e436bb69022eea52fe808a2c35c52f",
    "0.7.0": "6bddcf993be26672e84ceaed8f40fe845a3f99d04a3f0fd9c1ac36394c701a87",
}
PREVIOUS = KNOWN_PREVIOUS_ROUTER_DIGESTS["0.6.0"]
ALLOWED_PREVIOUS_DIGESTS = frozenset(KNOWN_PREVIOUS_ROUTER_DIGESTS.values())


def file_manifest(files: dict[str, bytes]) -> dict[str, str]:
    return {key: hashlib.sha256(data).hexdigest() for key, data in sorted(files.items())}


def digest_manifest(manifest: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()


def digest(files: dict[str, bytes]) -> str:
    return digest_manifest(file_manifest(files))


def _check_safe_dir_path(path: Path) -> None:
    if path.is_symlink() or path.resolve() != path:
        raise ValueError("Refusing a redirected destination")
    if path.exists():
        is_reparse = bool(getattr(path.stat(), "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))
        if not path.is_dir() or is_reparse:
            raise ValueError("Expected a normal installation directory")


def inventory_manifest(directory: Path) -> dict[str, str]:
    manifest: dict[str, str] = {}
    for item in sorted(directory.rglob("*")):
        if item.is_symlink() or item.resolve(strict=True) != item:
            raise ValueError("Refusing redirected installation entries")
        if item.is_dir():
            is_reparse = bool(
                getattr(item.stat(), "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
            )
            if is_reparse:
                raise ValueError("Refusing redirected installation entries")
            continue
        if not item.is_file():
            raise ValueError("Expected regular files")
        rel = item.relative_to(directory).as_posix()
        manifest[rel] = hashlib.sha256(item.read_bytes()).hexdigest()
    return manifest


def inventory(directory: Path) -> str:
    return digest_manifest(inventory_manifest(directory))


def _check_safe_chain(base: Path, target: Path) -> None:
    rel = target.relative_to(base)
    current = base
    for part in rel.parts:
        current = current / part
        _check_safe_dir_path(current)


def update(home: Path, host: str, apply: bool, suite: bool = False) -> None:
    resolved_home = home.resolve()
    directory = resolved_home / HOSTS[host]
    _check_safe_chain(resolved_home, directory)

    standalone_router = resources()
    suite_map = suite_resources()
    payloads: dict[str, dict[str, bytes]] = (
        suite_map if suite else {ROUTER_SKILL: standalone_router}
    )
    clean_v1_router_digests = frozenset(
        {digest(standalone_router), digest(suite_map[ROUTER_SKILL])}
    )

    plan: list[tuple[str, Path, dict[str, bytes], dict[str, str], str, str | None]] = []
    for name, payload in payloads.items():
        target = directory / name
        _check_safe_chain(directory, target)
        expected_manifest = file_manifest(payload)
        expected_digest = digest_manifest(expected_manifest)
        before_digest = inventory(target) if target.exists() else None
        if before_digest == expected_digest:
            plan.append((name, target, payload, expected_manifest, expected_digest, "current"))
            continue
        allowed_prev = (
            (None, *ALLOWED_PREVIOUS_DIGESTS, *clean_v1_router_digests)
            if name == ROUTER_SKILL
            else (None,)
        )
        if before_digest not in allowed_prev:
            raise ValueError(
                f"{name}: existing files differ from clean supported packages (0.6.0, 0.7.0, or 1.0.0). "
                "Review them before updating."
            )
        plan.append((name, target, payload, expected_manifest, expected_digest, before_digest))

    pending = [item for item in plan if item[5] != "current"]
    if not pending:
        label = f"{len(plan)} suite skills" if suite else ROUTER_SKILL
        print(f"{host}: already current ({label})")
        return

    if not apply:
        for name, target, _, _, _, status in plan:
            state = "current" if status == "current" else "eligible"
            print(f"{host}: {name} {state}, no writes. Destination: {target}")
        return

    directory.mkdir(parents=True, exist_ok=True)
    stage = directory.parent / f".pde-upgrade-{uuid.uuid4().hex}"
    stage.mkdir(mode=0o700)
    backup_root = stage / "previous"

    # Stage and verify per-file SHA-256 of EVERY skill outside discovery before touching any live target.
    staged_paths: dict[str, Path] = {}
    for name, _, payload, expected_manifest, _, _ in pending:
        export(stage, name, payload, False)
        staged = stage / name
        if inventory_manifest(staged) != expected_manifest:
            raise ValueError(f"Staging per-file SHA-256 verification failed for {name} at {stage}")
        staged_paths[name] = staged

    swapped: list[tuple[str, Path, Path | None]] = []
    has_backups = False
    try:
        for name, target, payload, expected_manifest, expected_digest, before_digest in pending:
            if before_digest is not None:
                if not target.exists() or inventory(target) != before_digest:
                    raise ValueError(f"{name}: destination changed during update. Staging retained at {stage}")
                backup_root.mkdir(exist_ok=True)
                backup = backup_root / name
                target.rename(backup)
                # Record rollback entry IMMEDIATELY after moving live target to backup so a
                # subsequent rename failure restores target instead of leaving it deleted.
                swapped.append((name, target, backup))
                has_backups = True
                print(f"{host}: backup {backup}")
            else:
                backup = None
                if target.exists() or target.is_symlink():
                    raise ValueError(f"{name}: destination appeared during update")

            staged_paths[name].rename(target)
            if backup is None:
                swapped.append((name, target, None))

            actual_manifest = inventory_manifest(target)
            if actual_manifest != expected_manifest or digest_manifest(actual_manifest) != expected_digest:
                raise ValueError(
                    f"{name}: post-swap per-file SHA-256 readback failed. Inspect destination and backup."
                )
    except (OSError, ValueError):
        rollback_dir = stage / "rolled-back"
        for name, target, backup in reversed(swapped):
            try:
                if target.exists() and not target.is_symlink():
                    rollback_dir.mkdir(exist_ok=True)
                    target.rename(rollback_dir / name)
                if backup is not None and backup.exists() and not target.exists() and not target.is_symlink():
                    backup.rename(target)
            except OSError:
                pass
        raise

    if not has_backups:
        stage.rmdir()

    for name, target, payload, _, expected_digest, _ in pending:
        print(f"{host}: verified {name} ({len(payload)} files, {expected_digest}) at {target}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Install or update PDE 1.0 (router or full 16-skill --suite). Default is dry run."
    )
    parser.add_argument("hosts", choices=HOSTS, nargs="+")
    parser.add_argument("--suite", action="store_true", help="Install/update all 16 skills (router + 15 pde-* specialists)")
    parser.add_argument("--apply", action="store_true", help="Apply staged atomic updates (default is dry run)")
    args = parser.parse_args()
    failed = False
    for host in dict.fromkeys(args.hosts):
        try:
            update(Path.home(), host, args.apply, suite=args.suite)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"{host}: {exc}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
