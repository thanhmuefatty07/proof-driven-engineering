import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from check_evidence import reject_constant, unique_object, validate


ROUTES = {
    "research": ("research", ("read",)),
    "diagnose": ("diagnosis", ("read",)),
    "design": ("architecture-performance", ("read",)),
    "implement": ("implementation", ("edit",)),
    "migrate": ("migration", ("edit", "operate")),
    "optimize": ("architecture-performance", ("read", "edit", "operate")),
    "test": ("testing-quality", ("read", "edit")),
    "review": ("review-verification", ("read",)),
    "operate": ("operations", ("read", "operate")),
    "release": ("delivery", ("edit", "publish", "operate")),
}
BOUNDARIES = {
    "dependency": "dependency-grounding",
    "ui": "interface",
    "security": "security-red-team",
    "systems": "systems-performance",
    "data": "migration",
    "continuity": "continuity-tools",
}
INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def require(valid, message):
    if not valid:
        raise ValueError(message)


def fields(value, required, optional):
    require(isinstance(value, dict), "Expected an object")
    require(required <= value.keys(), "Missing fields: " + ", ".join(sorted(required - value.keys())))
    require(value.keys() <= required | optional, "Unexpected field in brief")


def text(value, key):
    require(isinstance(value, str) and value.strip() and not INVALID_XML.search(value),
            f"{key} must be nonempty XML-compatible text")
    return value


def strings(step, key):
    items = step.get(key, [])
    require(isinstance(items, list), f"{key} must be a list")
    return [text(item, key) for item in items]


def identifier(value):
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", text(value, "id")), "Invalid ID")
    return value


def compile_task(brief):
    fields(brief, {"schema_version", "goal", "constraints", "requirements"}, {"context", "assumptions"})
    require(type(brief["schema_version"]) is int and brief["schema_version"] == 1, "Expected schema version 1")
    root = ET.Element("task", schema_version="1")
    ET.SubElement(root, "goal").text = text(brief["goal"], "goal")
    for key, tag in (("constraints", "constraint"), ("context", "context"), ("assumptions", "assumption")):
        for item in strings(brief, key):
            ET.SubElement(root, tag).text = item
    steps = brief["requirements"]
    require(isinstance(steps, list) and steps, "At least one requirement is required")
    ids = set()
    for step in steps:
        fields(step, {"id", "intent", "effect", "source", "target", "need", "accept", "checks"},
               {"boundaries", "skills", "blocked_by"})
        rid = identifier(step["id"])
        require(rid not in ids, "Duplicate requirement ID")
        ids.add(rid)
        intent = text(step["intent"], "intent")
        require(intent in ROUTES, f"{rid}: unknown intent")
        route, effects = ROUTES[intent]
        effect = text(step["effect"], "effect")
        require(effect in effects, f"{rid}: effect incompatible with intent")
        node = ET.SubElement(root, "requirement", id=rid, intent=intent, effect=effect)
        for key in ("source", "target", "need", "accept", "blocked_by"):
            if key in step:
                ET.SubElement(node, key).text = text(step[key], key)
        procedures = [route]
        for boundary in strings(step, "boundaries"):
            require(boundary in BOUNDARIES, f"{rid}: unknown boundary")
            ET.SubElement(node, "boundary").text = boundary
            procedures.append(BOUNDARIES[boundary])
        if effect in ("operate", "publish"):
            procedures.append(BOUNDARIES["continuity"])
        for name in dict.fromkeys(procedures):
            path = f"references/{name}.md"
            require((Path(__file__).resolve().parents[1] / path).is_file(), f"Missing procedure: {path}")
            ET.SubElement(node, "procedure").text = path
        for skill in strings(step, "skills"):
            ET.SubElement(node, "skill").text = skill
        checks = strings(step, "checks")
        require(checks and len(set(checks)) == len(checks), f"{rid}: unique checks required")
        for check in checks:
            ET.SubElement(node, "check").text = identifier(check)
    canonical = json.dumps(brief, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    root.set("sha256", hashlib.sha256(canonical.encode("utf-8")).hexdigest())
    return root


def check_record(task, record, root):
    errors = validate(record, root)
    if errors:
        raise ValueError(errors[0])
    require(record["goal"] == task.findtext("goal") and record.get("contract_sha256") == task.get("sha256"),
            "Evidence belongs to a different or unbound task")
    expected = {step.get("id"): sorted(c.text for c in step.findall("check"))
                for step in task.findall("requirement")}
    actual = {r["id"]: sorted(r["checks"]) for r in record["requirements"]}
    require(expected == actual, "Requirements or check assignments changed")


def read(path):
    with path.open(encoding="utf-8-sig") as stream:
        return json.load(stream, object_pairs_hook=unique_object, parse_constant=reject_constant)


def main():
    parser = argparse.ArgumentParser(description="Render a structured task or verify a bound evidence record")
    parser.add_argument("brief", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        task = compile_task(read(args.brief))
        if args.evidence is None:
            ET.indent(task)
            data = ET.tostring(task, encoding="utf-8", xml_declaration=True)
            sys.stdout.buffer.write(data.replace(b"\r", b"&#13;") + b"\n")
        if task.find("./requirement/blocked_by") is not None:
            print("Unresolved requirement. Reconcile before completion.", file=sys.stderr)
            return 2
        if args.evidence is not None:
            check_record(task, read(args.evidence), args.root)
            print("Brief, recorded coverage and input hashes agree. Execution is not attested.")
    except (OSError, RecursionError, UnicodeError, json.JSONDecodeError) as exc:
        print(f"Cannot process task inputs ({type(exc).__name__})", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
