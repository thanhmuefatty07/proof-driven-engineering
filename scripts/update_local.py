import argparse
import hashlib
import json
import stat
import sys
import uuid
from pathlib import Path

from build_skills import SOURCE, export, resources


HOSTS = {"antigravity": ".gemini/config/skills", "codex": ".agents/skills"}
PREVIOUS = "c898bc3479a2700b2ec784fabdccac5f67e436bb69022eea52fe808a2c35c52f"


def digest(files):
    manifest = {key: hashlib.sha256(data).hexdigest() for key, data in files.items()}
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()


def inventory(directory):
    files = {}
    for item in directory.rglob("*"):
        if item.resolve(strict=True) != item:
            raise ValueError("Refusing redirected installation entries")
        if item.is_dir():
            continue
        if not item.is_file():
            raise ValueError("Expected regular files")
        files[item.relative_to(directory).as_posix()] = item.read_bytes()
    return digest(files)


def update(home, host, apply):
    directory = home.resolve() / HOSTS[host]
    target = directory / SOURCE.name
    for path in (directory.parent, directory, target):
        if path.is_symlink() or path.resolve() != path:
            raise ValueError("Refusing a redirected destination")
        if path.exists():
            if not path.is_dir() or getattr(path.stat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError("Expected a normal installation directory")
    payload = resources()
    expected = digest(payload)
    before = inventory(target) if target.exists() else None
    if before == expected:
        print(f"{host}: already current ({expected})")
        return
    if before not in (None, PREVIOUS):
        raise ValueError("Existing files differ from the clean 0.6.0 package. Review them before updating.")
    if not apply:
        print(f"{host}: eligible, no writes. Destination: {target}")
        return
    directory.mkdir(parents=True, exist_ok=True)
    stage = directory.parent / f".pde-upgrade-{uuid.uuid4().hex}"
    stage.mkdir(mode=0o700)
    staged = stage / SOURCE.name
    backup = stage / "previous"
    export(stage, SOURCE.name, payload, False)
    if inventory(staged) != expected:
        raise ValueError(f"Staging verification failed at {stage}")
    if before:
        if inventory(target) != before:
            raise ValueError(f"Destination changed. Staging retained at {stage}")
        target.rename(backup)
        print(f"{host}: backup {backup}")
    try:
        if target.exists() or target.is_symlink():
            raise ValueError("Destination appeared during update")
        staged.rename(target)
        if inventory(target) != expected:
            raise ValueError("Readback failed. Inspect destination and backup before retrying.")
    except (OSError, ValueError):
        if backup.exists() and not target.exists() and not target.is_symlink():
            backup.rename(target)
        raise
    if not before:
        stage.rmdir()
    print(f"{host}: verified {len(payload)} files ({expected}) at {target}")


def main():
    parser = argparse.ArgumentParser(description="Install or update a clean 0.6.0 copy. Default is dry run.")
    parser.add_argument("hosts", choices=HOSTS, nargs="+")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    failed = False
    for host in dict.fromkeys(args.hosts):
        try:
            update(Path.home(), host, args.apply)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"{host}: {exc}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
