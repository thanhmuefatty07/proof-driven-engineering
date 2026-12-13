import argparse
import hashlib
import json
import re
import sys
from pathlib import Path, PurePosixPath


VALID_SCHEMA_VERSIONS = (1, 2)
VALID_CHECK_KINDS = ("positive", "negative", "mutation", "differential", "readback")


def _validate_not_verified(entries: object, errors: list[str]) -> None:
    if not isinstance(entries, list):
        errors.append("not_verified must be a list when provided")
        return
    for idx, entry in enumerate(entries):
        if isinstance(entry, str):
            if not entry.strip():
                errors.append(f"not_verified[{idx}] must be nonempty")
        elif isinstance(entry, dict):
            boundary = entry.get("boundary")
            reason = entry.get("reason")
            extra = set(entry.keys()) - {"boundary", "reason"}
            if extra:
                errors.append(f"not_verified[{idx}] has unexpected fields: {', '.join(sorted(extra))}")
            if not isinstance(boundary, str) or not boundary.strip():
                errors.append(f"not_verified[{idx}].boundary must be nonempty text")
            if not isinstance(reason, str) or not reason.strip():
                errors.append(f"not_verified[{idx}].reason must be nonempty text")
        else:
            errors.append(f"not_verified[{idx}] must be a string or {{boundary, reason}} object")


def _validate_waves(waves: object, requirement_ids: set[str], errors: list[str]) -> None:
    if not isinstance(waves, list) or not waves:
        errors.append("waves must be a nonempty list when provided")
        return
    seen_waves: set[int] = set()
    covered_reqs: set[str] = set()
    for idx, entry in enumerate(waves):
        if not isinstance(entry, dict):
            errors.append(f"waves[{idx}] must be an object")
            continue
        wave_num = entry.get("wave")
        reqs = entry.get("requirements")
        if type(wave_num) is not int or wave_num < 1:
            errors.append(f"waves[{idx}].wave must be a positive integer")
            continue
        if wave_num in seen_waves:
            errors.append(f"Duplicate wave number: {wave_num}")
        seen_waves.add(wave_num)
        if not isinstance(reqs, list) or not reqs:
            errors.append(f"waves[{idx}].requirements must be a nonempty list")
            continue
        for rid in reqs:
            if not isinstance(rid, str) or rid not in requirement_ids:
                errors.append(f"wave {wave_num}: unknown requirement id {rid!r}")
            elif rid in covered_reqs:
                errors.append(f"wave {wave_num}: duplicate requirement id {rid!r}")
            else:
                covered_reqs.add(rid)
    if covered_reqs and covered_reqs != requirement_ids:
        missing = sorted(requirement_ids - covered_reqs)
        errors.append(f"waves missing requirements: {', '.join(missing)}")


def validate(record: object, root: Path) -> list[str]:
    errors: list[str] = []
    if not isinstance(record, dict):
        return ["Record must be an object"]
    version = record.get("schema_version")
    if type(version) is not int or version not in VALID_SCHEMA_VERSIONS:
        errors.append("schema_version must be integer 1 or 2")
    if not isinstance(record.get("goal"), str) or not record["goal"].strip():
        errors.append("A current goal is required")
    if "not_verified" in record:
        _validate_not_verified(record["not_verified"], errors)

    root = Path(root).resolve()
    checks = record.get("checks")
    requirements = record.get("requirements")
    if not isinstance(checks, list) or not checks:
        return errors + ["At least one check is required"]
    if not isinstance(requirements, list) or not requirements:
        return errors + ["At least one requirement is required"]

    check_ids: set[str] = set()
    for check in checks:
        if not isinstance(check, dict):
            errors.append("Each check must be an object")
            continue
        check_id = check.get("id")
        if not isinstance(check_id, str) or not check_id.strip():
            errors.append("Each check needs a nonempty id")
            continue
        if check_id in check_ids:
            errors.append(f"Duplicate check id: {check_id}")
        check_ids.add(check_id)
        if check.get("status") != "pass":
            errors.append(f"{check_id}: check is not recorded as passing")
        if type(check.get("exit_code")) is not int or check["exit_code"] != 0:
            errors.append(f"{check_id}: pass requires integer exit_code 0")
        if not isinstance(check.get("command"), str) or not check["command"].strip():
            errors.append(f"{check_id}: actual command is required")
        if "check_kind" in check:
            kind = check["check_kind"]
            if not isinstance(kind, str) or kind not in VALID_CHECK_KINDS:
                errors.append(
                    f"{check_id}: check_kind must be one of {', '.join(VALID_CHECK_KINDS)}"
                )
        inputs = check.get("inputs")
        if not isinstance(inputs, dict) or not inputs:
            errors.append(f"{check_id}: input hashes are required")
            continue
        for name, digest in inputs.items():
            if not isinstance(name, str) or not name or "\\" in name or ":" in name:
                errors.append(f"{check_id}: input path must be relative POSIX text")
                continue
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or "\x00" in name:
                errors.append(f"{check_id}: unsafe input path")
                continue
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                errors.append(f"{check_id}: malformed SHA-256")
                continue
            try:
                candidate = root / path
                source = candidate.resolve(strict=True)
                if not source.is_relative_to(root):
                    errors.append(f"{check_id}: input escapes the root")
                    continue
                if not source.is_file():
                    errors.append(f"{check_id}: input must be a regular file")
                    continue
                with source.open("rb") as stream:
                    current = hashlib.file_digest(stream, "sha256").hexdigest()
            except (OSError, ValueError, RuntimeError) as exc:
                errors.append(f"{check_id}: input unreadable ({type(exc).__name__})")
                continue
            if current != digest:
                errors.append(f"{check_id}: input changed; rerun affected verification")

    requirement_ids: set[str] = set()
    req_waves: dict[str, int] = {}
    for requirement in requirements:
        if not isinstance(requirement, dict):
            errors.append("Each requirement must be an object")
            continue
        requirement_id = requirement.get("id")
        if not isinstance(requirement_id, str) or not requirement_id.strip():
            errors.append("Each requirement needs a nonempty id")
            continue
        if requirement_id in requirement_ids:
            errors.append(f"Duplicate requirement id: {requirement_id}")
        requirement_ids.add(requirement_id)
        if "wave" in requirement:
            wave_val = requirement["wave"]
            if type(wave_val) is not int or wave_val < 1:
                errors.append(f"{requirement_id}: wave must be a positive integer")
            else:
                req_waves[requirement_id] = wave_val
        references = requirement.get("checks")
        if not isinstance(references, list) or not references:
            errors.append(f"{requirement_id}: acceptance checks are required")
            continue
        seen: set[str] = set()
        for reference in references:
            if not isinstance(reference, str) or reference not in check_ids:
                errors.append(f"{requirement_id}: acceptance check is missing")
            elif reference in seen:
                errors.append(f"{requirement_id}: duplicate acceptance check")
            else:
                seen.add(reference)

    if "waves" in record:
        _validate_waves(record["waves"], requirement_ids, errors)
        if isinstance(record["waves"], list):
            for entry in record["waves"]:
                if not isinstance(entry, dict):
                    continue
                w_num = entry.get("wave")
                reqs = entry.get("requirements")
                if type(w_num) is int and isinstance(reqs, list):
                    for rid in reqs:
                        if isinstance(rid, str) and rid in req_waves and req_waves[rid] != w_num:
                            errors.append(
                                f"{rid}: requirement wave {req_waves[rid]} conflicts with waves entry {w_num}"
                            )
    return errors


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    raise ValueError("Nonstandard JSON constant")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check recorded coverage and input freshness")
    parser.add_argument("record", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        with args.record.open(encoding="utf-8-sig") as stream:
            record = json.load(stream, object_pairs_hook=unique_object, parse_constant=reject_constant)
        errors = validate(record, args.root)
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Evidence record unavailable or invalid ({type(exc).__name__})", file=sys.stderr)
        return 1
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    not_verified = record.get("not_verified") if isinstance(record, dict) else None
    suffix = f" ({len(not_verified)} unverified boundary disclosure(s) recorded)." if not_verified else ""
    print(f"Recorded coverage and current input hashes validated; command execution is not attested.{suffix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
