import argparse
import hashlib
import json
import stat
import sys
import uuid
from pathlib import Path

from build_skills import ROUTER_SKILL, SOURCE, export, resources, suite_resources


HOSTS = {
    "antigravity": ".gemini/config/skills",
    "codex": ".agents/skills",
    "claude": ".claude/skills",
}
KNOWN_PREVIOUS_ROUTER_DIGESTS = {
    "0.6.0": "c898bc3479a2700b2ec784fabdccac5f67e436bb69022eea52fe808a2c35c52f",
    "0.7.0": "6bddcf993be26672e84ceaed8f40fe845a3f99d04a3f0fd9c1ac36394c701a87",
    "1.0.0-standalone": "0e3cf62631e8f3222ea1b0957f7088a1c4d1e5019e56909e1f0f5bb06c4f0396",
    "1.0.0-suite": "b13aa7cc08ba2b8d914c0c51a5891bdaa19bd67998396225c72fdbfbee43ee1c",
    "2.0.0-standalone": "30fa803648ee89131f85e43223d6d0012d04458e489bac3f3ec156f2c2bfdda7",
    "2.0.0-suite": "e81a4b9e3d1616e45fed26c59938c131e8ea89b5a99a065f8a9df9b993f09453",
}
KNOWN_PREVIOUS_SKILL_DIGESTS: dict[str, frozenset[str]] = {
    ROUTER_SKILL: frozenset(KNOWN_PREVIOUS_ROUTER_DIGESTS.values()),
    "pde-research": frozenset({
        "f6d38c241d16941226307975fafda03ff6cc247628e61f0c1fe992dd06f735e6",
        "5f5b45fa236b9a0ea87c72252f469c6528c8437a7fde0dba10148340b35942bb",
    }),
    "pde-design": frozenset({
        "c7e08ae6b9ec034a8334287c5b001dde55ddfcb6332eb38601c28e6f8606cc25",
        "6a7cf5eb62cc604d23b816de6ba3c2a2184ae988d8fd178c4894e872a8bd1a8e",
    }),
    "pde-plan": frozenset({
        "37384bd2b74a9893b79071bbaad675c5f9f9cea3d93545a44c3cc962f6c88650",
        "a3d38bdc560d8716b581d342dd697e6b684cf6d91c144514217d2235ce0f2417",
    }),
    "pde-implement": frozenset({
        "776cc23040372a18909745ecf039c1a024d20965898c5f720615003fc5372920",
        "4107b5b5b28111a7b934956ef8d329e7aca14c0cac9f8b9dfda7fd4c42079155",
    }),
    "pde-diagnose": frozenset({
        "409bfb8559bb08fde01fe5ca10effb7d16e54b0f21c19d2f58ef00e258dc038d",
        "6595d995b91db2c3a77559c476a1be48aa246442981ed40d6292d5513cbcd768",
    }),
    "pde-test": frozenset({
        "36e3c3c698488929a6f4a8b1ca66aabc90efe750c2d71f867826887574b2d630",
        "0a42cb0b339bb338f7794dcb8963a53344a8acc7a056d02302370188f5dc4f2f",
    }),
    "pde-review": frozenset({
        "34e7ffd4a7bb7f7a2e8ed2336a357da22b3c7600074a7ebb9a600b9ce8f0dea9",
        "57c39875b12559088eb41236e6050775d1fd0cf8e0258d6c653921b91cd6e08f",
    }),
    "pde-optimize": frozenset({
        "065bd7d986e7c61687bdab48d7bd5bcedcb56dc59d39083bcec45eb62a03ccb1",
        "5f5004254632804e0f6453b1e968ffaef156ff3d0270fcd2daa838430726a9b9",
    }),
    "pde-systems": frozenset({
        "ac09ab5e632ef7c24feaf8d43a35e5479316722ac71b0e496e2ada3eccd00b9b",
        "35a9382cd5b4e1245e7c1091d22ec87ebb109ec60dff6fd6c536ef20fcc1437b",
    }),
    "pde-security": frozenset({
        "0a30f7e7761d6fa7098ad5ca1d5919fe38cd3abbc115215dd1f9a79e41c16d54",
        "035aa2a176088ce2d266f6d652ef4a11adf698c615aa7231d29c8ef71e0889ec",
    }),
    "pde-ui": frozenset({
        "991a3073ba48668121d11a160901f083511ccd1df4831ce059b85d239dfa00fd",
        "3cd1cff66fef65f8c16407e226185a6087526cb96032116c0617972e548d41c6",
    }),
    "pde-migrate": frozenset({
        "7494f06e047b67856cd743973526d91a4993a066f4f33668cc598cd54b6635e0",
        "4055b4ec3eb8e1acc3b62eb316631585ec85e72c7d115d83d389278d216c3048",
    }),
    "pde-operate": frozenset({
        "09f17d35163e5049414aced270adf3a87a9a98acd0d6be979d1bf6e6507d97c7",
        "e8b8fa05f8ed27650ea3296eae888f0ff52a165ecfebd8d9c7c92eb308b7bdb5",
    }),
    "pde-release": frozenset({
        "df3a31cc21c8962b6e6f1e8cc3f894854dfc4201ab655fd6ed5b9e3c6e0e9c95",
        "944b7f9325152c79f26075ba6ced8c19671cee4ac30741bb2bcfcac4567784cc",
    }),
    "pde-verify": frozenset({
        "bfa1752c8005cce453110e29c9e849bf1b92aab80145a1d539920f9ef44ca55d",
        "89537743ec887292a097f316777eeaec3fdc93f899cf95f4da945d94def29133",
    }),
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
    clean_current_router_digests = frozenset(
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
            (None, *KNOWN_PREVIOUS_SKILL_DIGESTS.get(name, ()), *clean_current_router_digests)
            if name == ROUTER_SKILL
            else (None, *KNOWN_PREVIOUS_SKILL_DIGESTS.get(name, ()))
        )
        if before_digest not in allowed_prev:
            raise ValueError(
                f"{name}: existing files differ from clean supported packages (0.6.0, 0.7.0, 1.0.0, 2.0.0, or 3.0.0). "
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
        description="Install or update PDE 3.0 (router or full 17-skill --suite). Default is dry run."
    )
    parser.add_argument("hosts", choices=HOSTS, nargs="+")
    parser.add_argument("--suite", action="store_true", help="Install/update all 17 skills (router + 16 pde-* specialists)")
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
