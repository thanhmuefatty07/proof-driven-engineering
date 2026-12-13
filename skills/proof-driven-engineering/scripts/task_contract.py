import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from check_evidence import VALID_CHECK_KINDS, reject_constant, unique_object, validate


EFFECT_LEVELS = ("read", "local-verify", "edit", "operate", "publish")
EFFECT_RANK = {name: idx for idx, name in enumerate(EFFECT_LEVELS)}
COMPLEXITY_TIERS = ("fast", "standard", "full")
UNTRUSTED_TRUST_LEVELS = ("untrusted", "semi-trusted")
SOURCE_CLAUSE_DISPOSITIONS = ("constraint", "exclusion", "out_of_scope", "ambiguity", "cancelled")

V1_ROUTES = {
    "research": ("research", "research", ("read",)),
    "diagnose": ("diagnose", "diagnosis", ("read",)),
    "design": ("design", "architecture-performance", ("read",)),
    "implement": ("implement", "implementation", ("edit",)),
    "migrate": ("migrate", "migration", ("edit", "operate")),
    "optimize": ("optimize", "architecture-performance", ("read", "edit", "operate")),
    "test": ("test", "testing-quality", ("read", "edit")),
    "review": ("review", "review-verification", ("read",)),
    "operate": ("operate", "operations", ("read", "operate")),
    "release": ("release", "delivery", ("edit", "publish", "operate")),
}

V2_ROUTES = {
    "research": ("research", "research", ("read",)),
    "design": ("design", "architecture-performance", ("read",)),
    "plan": ("plan", "continuity-tools", ("read",)),
    "implement": ("implement", "implementation", ("edit",)),
    "diagnose": ("diagnose", "diagnosis", ("read", "local-verify")),
    "test": ("test", "testing-quality", ("read", "local-verify", "edit")),
    "review": ("review", "review-verification", ("read", "local-verify")),
    "optimize": ("optimize", "architecture-performance", ("read", "local-verify", "edit", "operate")),
    "systems": ("systems", "systems-performance", ("read", "local-verify", "edit", "operate")),
    "security": ("security", "security-red-team", ("read", "local-verify", "edit", "operate")),
    "ui": ("ui", "interface", ("read", "local-verify", "edit")),
    "migrate": ("migrate", "migration", ("read", "local-verify", "edit", "operate")),
    "operate": ("operate", "operations", ("read", "local-verify", "operate")),
    "release": ("release", "delivery", ("read", "local-verify", "edit", "operate", "publish")),
    "verify": ("verify", "review-verification", ("read", "local-verify")),
}

BOUNDARIES = {
    "dependency": ("research", "dependency-grounding"),
    "ui": ("ui", "interface"),
    "security": ("security", "security-red-team"),
    "systems": ("systems", "systems-performance"),
    "data": ("migrate", "migration"),
    "continuity": ("plan", "continuity-tools"),
}

NEGATIVE_CHECK_INTENTS = frozenset({"security", "review", "test"})
ROLLBACK_INTENTS = frozenset({"migrate", "operate", "release"})
MUTATING_EFFECTS = frozenset({"edit", "operate", "publish"})
FALSIFIER_INTENTS = frozenset({"design", "diagnose", "optimize", "systems"})
MAX_PRIMARY_SKILLS = 3

NEGATIVE_CHECK_TOKEN_RE = re.compile(
    r"(?:^|[._-])(neg|negative|deny|denied|reject|fail|failure|invalid|unauth|unauthorized|"
    r"adversarial|tamper|stale|escape|inject|injection|mutat|mutation|fuzz|forbid|forbidden|"
    r"block|blocked|error|boundary|cross[_-]?tenant|revoked|overflow|rollback)(?:$|[._-])",
    re.IGNORECASE,
)
INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def require(valid: bool, message: str) -> None:
    if not valid:
        raise ValueError(message)


def fields(value: object, required: set[str], optional: set[str], context: str = "brief") -> None:
    require(isinstance(value, dict), f"Expected an object in {context}")
    assert isinstance(value, dict)
    require(required <= value.keys(), f"Missing fields in {context}: " + ", ".join(sorted(required - value.keys())))
    require(value.keys() <= required | optional, f"Unexpected field in {context}")


def text(value: object, key: str) -> str:
    require(
        isinstance(value, str) and bool(value.strip()) and not INVALID_XML.search(value),
        f"{key} must be nonempty XML-compatible text",
    )
    assert isinstance(value, str)
    return value


def strings(container: dict[str, object], key: str) -> list[str]:
    items = container.get(key, [])
    require(isinstance(items, list), f"{key} must be a list")
    assert isinstance(items, list)
    return [text(item, key) for item in items]


def identifier(value: object, key: str = "id") -> str:
    s = text(value, key)
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", s) is not None, f"Invalid {key}")
    return s


def _xml_escape_text(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _xml_escape_attr(value: str) -> str:
    return _xml_escape_text(value).replace('"', "&quot;").replace("'", "&apos;")


def resolve_procedure(specialist: str, legacy_name: str | None, skill_root: Path | None = None) -> str:
    root = (skill_root or Path(__file__).resolve().parents[1]).resolve()
    suite_candidate = root.parent / f"pde-{specialist}" / "SKILL.md"
    if suite_candidate.is_file():
        return f"../pde-{specialist}/SKILL.md"
    standalone_candidate = root / "references" / "specialists" / f"pde-{specialist}.md"
    if standalone_candidate.is_file():
        return f"references/specialists/pde-{specialist}.md"
    if legacy_name:
        legacy_candidate = root / "references" / f"{legacy_name}.md"
        if legacy_candidate.is_file():
            return f"references/{legacy_name}.md"
    raise ValueError(f"Missing procedure for pde-{specialist}")


def _compute_dag_waves(
    order: list[str],
    deps_map: dict[str, list[str]],
) -> tuple[dict[str, int], list[dict[str, object]]]:
    id_set = set(order)
    for rid in order:
        seen: set[str] = set()
        for dep in deps_map[rid]:
            require(dep != rid, f"{rid}: self-loop in depends_on")
            require(dep in id_set, f"{rid}: unknown dependency {dep!r} in depends_on")
            require(dep not in seen, f"{rid}: duplicate dependency {dep!r} in depends_on")
            seen.add(dep)

    in_degree = {rid: len(deps_map[rid]) for rid in order}
    dependents: dict[str, list[str]] = {rid: [] for rid in order}
    for rid in order:
        for dep in deps_map[rid]:
            dependents[dep].append(rid)

    wave_of: dict[str, int] = {}
    waves: list[dict[str, object]] = []
    ready = [rid for rid in order if in_degree[rid] == 0]
    wave_idx = 0
    visited = 0
    while ready:
        wave_idx += 1
        waves.append({"wave": wave_idx, "requirements": list(ready)})
        next_ready: list[str] = []
        for rid in ready:
            wave_of[rid] = wave_idx
            visited += 1
            for child in dependents[rid]:
                in_degree[child] -= 1
                if in_degree[child] == 0:
                    next_ready.append(child)
        # Preserve input ordering within each wave.
        next_ready_set = set(next_ready)
        ready = [rid for rid in order if rid in next_ready_set]

    if visited != len(order):
        # Identify a concrete cycle for diagnostics.
        color: dict[str, int] = {rid: 0 for rid in order}
        parent: dict[str, str | None] = {rid: None for rid in order}
        cycle_path: list[str] = []

        def dfs(node: str) -> bool:
            color[node] = 1
            for dep in deps_map[node]:
                if color[dep] == 1:
                    cycle_path.append(dep)
                    cur: str | None = node
                    while cur is not None and cur != dep:
                        cycle_path.append(cur)
                        cur = parent[cur]
                    cycle_path.append(dep)
                    return True
                if color[dep] == 0:
                    parent[dep] = node
                    if dfs(dep):
                        return True
            color[node] = 2
            return False

        for rid in order:
            if color[rid] == 0 and dfs(rid):
                break
        detail = " -> ".join(cycle_path) if cycle_path else "cycle detected"
        raise ValueError(f"Cycle detected in depends_on: {detail}")

    return wave_of, waves


def _has_negative_or_adversarial_check(checks: list[str], check_kinds: dict[str, str]) -> bool:
    if check_kinds:
        return any(kind in ("negative", "mutation") for kind in check_kinds.values())
    return any(NEGATIVE_CHECK_TOKEN_RE.search(cid) is not None for cid in checks)


def _lint_v2(
    brief: dict[str, object],
    req_records: list[dict[str, object]],
    source_clauses: list[dict[str, object]],
    req_ids: set[str],
    authority_ceiling: str,
    complexity_tier: str,
    top_rival: str | None,
) -> list[dict[str, object]]:
    findings: list[dict[str, object]] = []

    def add(severity: str, code: str, message: str, req_id: str | None = None) -> None:
        findings.append(
            {
                "severity": severity,
                "code": code,
                "requirement_id": req_id,
                "message": message,
            }
        )

    ceiling_rank = EFFECT_RANK[authority_ceiling]
    if complexity_tier == "full" and not source_clauses:
        add("error", "missing_source_clauses", "full complexity_tier requires source_clauses mapping")
    elif complexity_tier == "standard" and not source_clauses:
        add("warning", "missing_source_clauses", "standard complexity_tier has no source_clauses recorded")

    if complexity_tier == "fast" and (len(req_records) > 2 or authority_ceiling in ("operate", "publish")):
        add(
            "warning",
            "fast_tier_overcomplex",
            "fast tier is intended for small low-risk local tasks; consider standard or full tier",
        )

    for clause in source_clauses:
        cid = str(clause["id"])
        targets = clause["mapped_to"]
        assert isinstance(targets, list)
        invalid = [t for t in targets if t not in req_ids and t not in SOURCE_CLAUSE_DISPOSITIONS]
        if not targets or invalid:
            add(
                "error",
                "unmapped_source_clause",
                f"source clause {cid}: mapped_to must reference requirement IDs or valid dispositions",
            )

    for req in req_records:
        rid = str(req["id"])
        intent = str(req["intent"])
        effect = str(req["effect"])
        blocked = req["effective_blocked_by"]
        primary_skills = req["primary_skills"]
        assert isinstance(primary_skills, list)

        if EFFECT_RANK[effect] > ceiling_rank:
            if blocked is None:
                add(
                    "error",
                    "authority_ceiling_exceeded",
                    f"{rid}: effect {effect!r} exceeds authority_ceiling {authority_ceiling!r}",
                    rid,
                )
            else:
                add(
                    "warning",
                    "blocked_above_ceiling",
                    f"{rid}: blocked step has effect {effect!r} above authority_ceiling {authority_ceiling!r}",
                    rid,
                )

        if len(primary_skills) > MAX_PRIMARY_SKILLS:
            add(
                "error",
                "too_many_skills",
                f"{rid}: resolves {len(primary_skills)} primary skills (max {MAX_PRIMARY_SKILLS}); split into separate wave requirements",
                rid,
            )

        if intent in NEGATIVE_CHECK_INTENTS:
            checks = req["checks"]
            check_kinds = req["check_kinds"]
            assert isinstance(checks, list) and isinstance(check_kinds, dict)
            if not _has_negative_or_adversarial_check(checks, check_kinds):
                add(
                    "error",
                    "missing_negative_check",
                    f"{rid}: {intent} requirement must include at least one negative or mutation check",
                    rid,
                )

        if intent in ROLLBACK_INTENTS and effect in MUTATING_EFFECTS and not req["rollback"]:
            add(
                "error",
                "missing_rollback",
                f"{rid}: mutating {intent} ({effect}) requires an explicit rollback plan",
                rid,
            )

        if complexity_tier == "full" and intent in FALSIFIER_INTENTS:
            if not req["falsifier"] and not req["rival_interpretation"] and not top_rival:
                add(
                    "error",
                    "missing_falsifier_or_rival",
                    f"{rid}: full-tier {intent} requires a falsifier or rival_interpretation",
                    rid,
                )

    return findings


def _compile_v1(brief: dict[str, object], skill_root: Path | None = None) -> dict[str, object]:
    fields(brief, {"schema_version", "goal", "constraints", "requirements"}, {"context", "assumptions"})
    goal = text(brief["goal"], "goal")
    constraints = strings(brief, "constraints")
    context_items = strings(brief, "context")
    assumptions = strings(brief, "assumptions")
    steps = brief["requirements"]
    require(isinstance(steps, list) and bool(steps), "At least one requirement is required")
    assert isinstance(steps, list)

    ids: set[str] = set()
    req_records: list[dict[str, object]] = []
    max_effect_rank = 0
    for step in steps:
        fields(
            step,
            {"id", "intent", "effect", "source", "target", "need", "accept", "checks"},
            {"boundaries", "skills", "blocked_by"},
            context="requirement",
        )
        assert isinstance(step, dict)
        rid = identifier(step["id"])
        require(rid not in ids, "Duplicate requirement ID")
        ids.add(rid)
        intent = text(step["intent"], "intent")
        require(intent in V1_ROUTES, f"{rid}: unknown intent")
        specialist, legacy_route, effects = V1_ROUTES[intent]
        effect = text(step["effect"], "effect")
        require(effect in effects, f"{rid}: effect incompatible with intent")
        max_effect_rank = max(max_effect_rank, EFFECT_RANK[effect])

        boundaries = strings(step, "boundaries")
        procedure_specs: list[tuple[str, str]] = [(specialist, legacy_route)]
        for boundary in boundaries:
            require(boundary in BOUNDARIES, f"{rid}: unknown boundary")
            procedure_specs.append(BOUNDARIES[boundary])
        if effect in ("operate", "publish"):
            procedure_specs.append(BOUNDARIES["continuity"])

        procedures: list[str] = []
        primary_skills: list[str] = []
        for spec_name, leg_name in procedure_specs:
            path = resolve_procedure(spec_name, leg_name, skill_root=skill_root)
            if path not in procedures:
                procedures.append(path)
            skill_label = f"pde-{spec_name}"
            if skill_label not in primary_skills:
                primary_skills.append(skill_label)

        extra_skills = strings(step, "skills")
        for sk in extra_skills:
            if sk not in primary_skills:
                primary_skills.append(sk)

        checks = strings(step, "checks")
        require(bool(checks) and len(set(checks)) == len(checks), f"{rid}: unique checks required")
        checks = [identifier(c, "check") for c in checks]
        blocked_by = text(step["blocked_by"], "blocked_by") if "blocked_by" in step else None

        req_records.append(
            {
                "id": rid,
                "intent": intent,
                "effect": effect,
                "source": text(step["source"], "source"),
                "target": text(step["target"], "target"),
                "need": text(step["need"], "need"),
                "accept": text(step["accept"], "accept"),
                "boundaries": boundaries,
                "procedures": procedures,
                "skills": extra_skills,
                "primary_skills": primary_skills,
                "checks": checks,
                "check_kinds": {},
                "depends_on": [],
                "wave": 1,
                "blocked_by": blocked_by,
                "effective_blocked_by": blocked_by,
                "falsifier": None,
                "rival_interpretation": None,
                "rollback": None,
            }
        )

    canonical = json.dumps(brief, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "schema_version": 1,
        "contract_sha256": digest,
        "goal": goal,
        "complexity_tier": "standard",
        "authority_ceiling": EFFECT_LEVELS[max_effect_rank],
        "constraints": constraints,
        "exclusions": [],
        "context": context_items,
        "assumptions": assumptions,
        "source_clauses": [],
        "untrusted_inputs": [],
        "rival_interpretation": None,
        "waves": [{"wave": 1, "requirements": [str(r["id"]) for r in req_records]}],
        "requirements": req_records,
        "lint": [],
    }


def _compile_v2(brief: dict[str, object], skill_root: Path | None = None) -> dict[str, object]:
    fields(
        brief,
        {"schema_version", "goal", "complexity_tier", "authority_ceiling", "constraints", "requirements"},
        {"exclusions", "source_clauses", "untrusted_inputs", "context", "assumptions", "rival_interpretation"},
    )
    goal = text(brief["goal"], "goal")
    tier = text(brief["complexity_tier"], "complexity_tier")
    require(tier in COMPLEXITY_TIERS, f"complexity_tier must be one of {', '.join(COMPLEXITY_TIERS)}")
    ceiling = text(brief["authority_ceiling"], "authority_ceiling")
    require(ceiling in EFFECT_LEVELS, f"authority_ceiling must be one of {', '.join(EFFECT_LEVELS)}")

    constraints = strings(brief, "constraints")
    exclusions = strings(brief, "exclusions")
    context_items = strings(brief, "context")
    assumptions = strings(brief, "assumptions")
    top_rival = (
        text(brief["rival_interpretation"], "rival_interpretation")
        if "rival_interpretation" in brief
        else None
    )

    raw_untrusted = brief.get("untrusted_inputs", [])
    require(isinstance(raw_untrusted, list), "untrusted_inputs must be a list")
    assert isinstance(raw_untrusted, list)
    untrusted_inputs: list[dict[str, object]] = []
    for idx, entry in enumerate(raw_untrusted):
        fields(entry, {"source", "trust", "summary"}, {"ignored_imperatives"}, context=f"untrusted_inputs[{idx}]")
        assert isinstance(entry, dict)
        trust = text(entry["trust"], "trust")
        require(
            trust in UNTRUSTED_TRUST_LEVELS,
            f"untrusted_inputs[{idx}].trust must be one of {', '.join(UNTRUSTED_TRUST_LEVELS)}",
        )
        untrusted_inputs.append(
            {
                "source": text(entry["source"], "source"),
                "trust": trust,
                "summary": text(entry["summary"], "summary"),
                "ignored_imperatives": strings(entry, "ignored_imperatives"),
            }
        )

    steps = brief["requirements"]
    require(isinstance(steps, list) and bool(steps), "At least one requirement is required")
    assert isinstance(steps, list)

    order: list[str] = []
    ids: set[str] = set()
    deps_map: dict[str, list[str]] = {}
    req_records: list[dict[str, object]] = []

    for step in steps:
        fields(
            step,
            {"id", "intent", "effect", "source", "target", "need", "accept", "checks"},
            {
                "boundaries",
                "skills",
                "blocked_by",
                "depends_on",
                "falsifier",
                "rival_interpretation",
                "rollback",
                "check_kinds",
            },
            context="requirement",
        )
        assert isinstance(step, dict)
        rid = identifier(step["id"])
        require(rid not in ids, "Duplicate requirement ID")
        ids.add(rid)
        order.append(rid)

        intent = text(step["intent"], "intent")
        require(intent in V2_ROUTES, f"{rid}: unknown intent")
        specialist, legacy_route, effects = V2_ROUTES[intent]
        effect = text(step["effect"], "effect")
        require(effect in effects, f"{rid}: effect incompatible with intent")

        boundaries = strings(step, "boundaries")
        procedure_specs: list[tuple[str, str]] = [(specialist, legacy_route)]
        for boundary in boundaries:
            require(boundary in BOUNDARIES, f"{rid}: unknown boundary")
            procedure_specs.append(BOUNDARIES[boundary])

        procedures: list[str] = []
        primary_skills: list[str] = []
        for spec_name, leg_name in procedure_specs:
            path = resolve_procedure(spec_name, leg_name, skill_root=skill_root)
            if path not in procedures:
                procedures.append(path)
            skill_label = f"pde-{spec_name}"
            if skill_label not in primary_skills:
                primary_skills.append(skill_label)

        extra_skills = strings(step, "skills")
        for sk in extra_skills:
            if sk not in primary_skills:
                primary_skills.append(sk)

        checks = strings(step, "checks")
        require(bool(checks) and len(set(checks)) == len(checks), f"{rid}: unique checks required")
        checks = [identifier(c, "check") for c in checks]
        check_set = set(checks)

        raw_kinds = step.get("check_kinds", {})
        require(isinstance(raw_kinds, dict), f"{rid}: check_kinds must be an object")
        assert isinstance(raw_kinds, dict)
        check_kinds: dict[str, str] = {}
        for k, v in raw_kinds.items():
            require(isinstance(k, str) and k in check_set, f"{rid}: check_kinds references unknown check {k!r}")
            kind_str = text(v, "check_kind")
            require(
                kind_str in VALID_CHECK_KINDS,
                f"{rid}: check_kinds[{k!r}] must be one of {', '.join(VALID_CHECK_KINDS)}",
            )
            check_kinds[k] = kind_str

        raw_deps = strings(step, "depends_on")
        deps = [identifier(d, "depends_on") for d in raw_deps]
        deps_map[rid] = deps

        blocked_by = text(step["blocked_by"], "blocked_by") if "blocked_by" in step else None
        falsifier = text(step["falsifier"], "falsifier") if "falsifier" in step else None
        rival = (
            text(step["rival_interpretation"], "rival_interpretation")
            if "rival_interpretation" in step
            else None
        )
        rollback = text(step["rollback"], "rollback") if "rollback" in step else None

        req_records.append(
            {
                "id": rid,
                "intent": intent,
                "effect": effect,
                "source": text(step["source"], "source"),
                "target": text(step["target"], "target"),
                "need": text(step["need"], "need"),
                "accept": text(step["accept"], "accept"),
                "boundaries": boundaries,
                "procedures": procedures,
                "skills": extra_skills,
                "primary_skills": primary_skills,
                "checks": checks,
                "check_kinds": check_kinds,
                "depends_on": deps,
                "wave": 1,
                "blocked_by": blocked_by,
                "effective_blocked_by": blocked_by,
                "falsifier": falsifier,
                "rival_interpretation": rival,
                "rollback": rollback,
            }
        )

    wave_of, waves = _compute_dag_waves(order, deps_map)
    req_by_id = {str(r["id"]): r for r in req_records}
    for wave_entry in waves:
        w_num = int(wave_entry["wave"])
        w_reqs = wave_entry["requirements"]
        assert isinstance(w_reqs, list)
        for rid in w_reqs:
            req = req_by_id[rid]
            req["wave"] = w_num
            if req["effective_blocked_by"] is None:
                for dep in req["depends_on"]:
                    if req_by_id[dep]["effective_blocked_by"] is not None:
                        req["effective_blocked_by"] = f"Blocked transitively by {dep}"
                        break

    raw_clauses = brief.get("source_clauses", [])
    require(isinstance(raw_clauses, list), "source_clauses must be a list")
    assert isinstance(raw_clauses, list)
    clause_ids: set[str] = set()
    source_clauses: list[dict[str, object]] = []
    for idx, entry in enumerate(raw_clauses):
        fields(entry, {"id", "text", "mapped_to"}, {"note"}, context=f"source_clauses[{idx}]")
        assert isinstance(entry, dict)
        cid = identifier(entry["id"], "source_clause.id")
        require(cid not in clause_ids, f"Duplicate source_clause id: {cid}")
        clause_ids.add(cid)
        ctext = text(entry["text"], "source_clause.text")
        raw_map = entry["mapped_to"]
        if isinstance(raw_map, str):
            mapped = [raw_map.strip()] if raw_map.strip() else []
        elif isinstance(raw_map, list):
            mapped = []
            for item in raw_map:
                require(
                    isinstance(item, str) and bool(item.strip()),
                    f"source_clauses[{idx}].mapped_to entries must be nonempty strings",
                )
                mapped.append(item.strip())
        else:
            raise ValueError(f"source_clauses[{idx}].mapped_to must be a string or list of strings")
        note = text(entry["note"], "source_clause.note") if "note" in entry else None
        source_clauses.append({"id": cid, "text": ctext, "mapped_to": mapped, "note": note})

    lint_findings = _lint_v2(
        brief, req_records, source_clauses, ids, ceiling, tier, top_rival
    )

    # Hard safety/structural invariants ALWAYS rejected during compile_brief:
    hard_codes = {"authority_ceiling_exceeded", "too_many_skills", "unmapped_source_clause"}
    hard_errors = [f for f in lint_findings if f["code"] in hard_codes]
    if hard_errors:
        raise ValueError(str(hard_errors[0]["message"]))

    canonical = json.dumps(brief, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return {
        "schema_version": 2,
        "contract_sha256": digest,
        "goal": goal,
        "complexity_tier": tier,
        "authority_ceiling": ceiling,
        "constraints": constraints,
        "exclusions": exclusions,
        "context": context_items,
        "assumptions": assumptions,
        "source_clauses": source_clauses,
        "untrusted_inputs": untrusted_inputs,
        "rival_interpretation": top_rival,
        "waves": waves,
        "requirements": req_records,
        "lint": lint_findings,
    }


def compile_brief(brief: object, skill_root: Path | None = None) -> dict[str, object]:
    require(isinstance(brief, dict), "Expected an object")
    assert isinstance(brief, dict)
    version = brief.get("schema_version")
    if type(version) is int and version == 1:
        return _compile_v1(brief, skill_root=skill_root)
    if type(version) is int and version == 2:
        return _compile_v2(brief, skill_root=skill_root)
    raise ValueError("Expected schema version 1 or 2")


def render_xml(compiled: dict[str, object]) -> ET.Element:
    version = int(compiled["schema_version"])
    if version == 1:
        root = ET.Element("task", schema_version="1", sha256=str(compiled["contract_sha256"]))
        ET.SubElement(root, "goal").text = str(compiled["goal"])
        for key, tag in (("constraints", "constraint"), ("context", "context"), ("assumptions", "assumption")):
            for item in compiled[key]:
                ET.SubElement(root, tag).text = str(item)
        for req in compiled["requirements"]:
            node = ET.SubElement(
                root,
                "requirement",
                id=str(req["id"]),
                intent=str(req["intent"]),
                effect=str(req["effect"]),
            )
            for key in ("source", "target", "need", "accept", "blocked_by"):
                if req.get(key) is not None:
                    ET.SubElement(node, key).text = str(req[key])
            for boundary in req["boundaries"]:
                ET.SubElement(node, "boundary").text = str(boundary)
            for path in req["procedures"]:
                ET.SubElement(node, "procedure").text = str(path)
            for skill in req["skills"]:
                ET.SubElement(node, "skill").text = str(skill)
            for check in req["checks"]:
                ET.SubElement(node, "check").text = str(check)
        return root

    root = ET.Element(
        "task",
        schema_version="2",
        complexity_tier=str(compiled["complexity_tier"]),
        authority_ceiling=str(compiled["authority_ceiling"]),
        sha256=str(compiled["contract_sha256"]),
    )
    ET.SubElement(root, "goal").text = str(compiled["goal"])
    if compiled.get("rival_interpretation"):
        ET.SubElement(root, "rival_interpretation").text = str(compiled["rival_interpretation"])
    for clause in compiled["source_clauses"]:
        cnode = ET.SubElement(
            root,
            "source_clause",
            id=str(clause["id"]),
            mapped_to=",".join(clause["mapped_to"]),
        )
        cnode.text = str(clause["text"])
    for key, tag in (
        ("constraints", "constraint"),
        ("exclusions", "exclusion"),
        ("context", "context"),
        ("assumptions", "assumption"),
    ):
        for item in compiled[key]:
            ET.SubElement(root, tag).text = str(item)
    for untrusted in compiled["untrusted_inputs"]:
        unode = ET.SubElement(
            root,
            "untrusted_data",
            source=str(untrusted["source"]),
            trust=str(untrusted["trust"]),
        )
        lines = [str(untrusted["summary"])]
        for imp in untrusted["ignored_imperatives"]:
            lines.append(f"[ignored-imperative] {imp}")
        unode.text = "\n".join(lines)
    for req in compiled["requirements"]:
        attrs = {
            "id": str(req["id"]),
            "intent": str(req["intent"]),
            "effect": str(req["effect"]),
            "wave": str(req["wave"]),
        }
        node = ET.SubElement(root, "requirement", **attrs)
        for key in ("source", "target", "need", "accept"):
            ET.SubElement(node, key).text = str(req[key])
        if req["effective_blocked_by"] is not None:
            ET.SubElement(node, "blocked_by").text = str(req["effective_blocked_by"])
        for dep in req["depends_on"]:
            ET.SubElement(node, "depends_on").text = str(dep)
        if req["falsifier"]:
            ET.SubElement(node, "falsifier").text = str(req["falsifier"])
        if req["rival_interpretation"]:
            ET.SubElement(node, "rival_interpretation").text = str(req["rival_interpretation"])
        if req["rollback"]:
            ET.SubElement(node, "rollback").text = str(req["rollback"])
        for boundary in req["boundaries"]:
            ET.SubElement(node, "boundary").text = str(boundary)
        for path in req["procedures"]:
            ET.SubElement(node, "procedure").text = str(path)
        for skill in req["primary_skills"]:
            ET.SubElement(node, "skill").text = str(skill)
        check_kinds = req["check_kinds"]
        for check in req["checks"]:
            c_attrs = {"kind": check_kinds[check]} if check in check_kinds else {}
            ET.SubElement(node, "check", **c_attrs).text = str(check)
    return root


def render_pin(compiled: dict[str, object]) -> str:
    reqs = compiled["requirements"]
    req_by_id = {str(r["id"]): r for r in reqs}
    wave_summaries: list[str] = []
    for wave in compiled["waves"]:
        items: list[str] = []
        for rid in wave["requirements"]:
            r = req_by_id[rid]
            status = "ready" if r["effective_blocked_by"] is None else f"blocked:{r['effective_blocked_by']}"
            items.append(f"{rid}({r['effect']}|{status})")
        wave_summaries.append(f"W{wave['wave']}=[{', '.join(items)}]")

    exclusions = compiled["exclusions"] or compiled["constraints"]
    excl_text = "; ".join(str(x) for x in exclusions[:5]) if exclusions else "None"
    if len(exclusions) > 5:
        excl_text += f" (+{len(exclusions) - 5} more)"

    clauses = compiled["source_clauses"]
    clause_line = (
        ", ".join(f"{c['id']}->{'/'.join(c['mapped_to'])}" for c in clauses[:8])
        + (f" (+{len(clauses) - 8} more)" if len(clauses) > 8 else "")
        if clauses
        else "None"
    )
    lines = [
        (
            f'<working_pin contract_sha256="{compiled["contract_sha256"]}" '
            f'tier="{compiled["complexity_tier"]}" '
            f'authority_ceiling="{compiled["authority_ceiling"]}">'
        ),
        f"Goal: {compiled['goal']}",
        f"Exclusions: {excl_text}",
        f"Waves: {' '.join(wave_summaries)}",
        f"Clauses: {clause_line}",
        "</working_pin>",
    ]
    return "\n".join(lines) + "\n"


def render_hybrid(compiled: dict[str, object]) -> str:
    out: list[str] = []
    out.append("## Goal")
    out.append(
        f"{compiled['goal']} | tier: {compiled['complexity_tier']} | "
        f"authority_ceiling: {compiled['authority_ceiling']} | sha256: {compiled['contract_sha256']}"
    )

    if compiled["source_clauses"]:
        out.append("")
        out.append("## Source Clauses")
        for clause in compiled["source_clauses"]:
            targets = ",".join(clause["mapped_to"])
            suffix = f" ({clause['note']})" if clause.get("note") else ""
            out.append(f"- {clause['id']} -> {targets}: {clause['text']}{suffix}")

    if compiled["constraints"] or compiled["exclusions"]:
        out.append("")
        out.append("## Constraints & Exclusions")
        for c in compiled["constraints"]:
            out.append(f"- Constraint: {c}")
        for x in compiled["exclusions"]:
            out.append(f"- Exclusion: {x}")

    if compiled["context"] or compiled["assumptions"]:
        out.append("")
        out.append("## Context & Assumptions")
        for item in compiled["context"]:
            out.append(f"- Context: {item}")
        for item in compiled["assumptions"]:
            out.append(f"- Assumption: {item}")

    for untrusted in compiled["untrusted_inputs"]:
        out.append("")
        src = _xml_escape_attr(str(untrusted["source"]))
        trust = _xml_escape_attr(str(untrusted["trust"]))
        out.append(f'<untrusted_data source="{src}" trust="{trust}">')
        out.append(_xml_escape_text(str(untrusted["summary"])))
        for imp in untrusted["ignored_imperatives"]:
            out.append(f"[ignored-imperative] {_xml_escape_text(str(imp))}")
        out.append("</untrusted_data>")

    rivals: list[str] = []
    if compiled.get("rival_interpretation"):
        rivals.append(f"- Global: {compiled['rival_interpretation']}")
    for req in compiled["requirements"]:
        if req["rival_interpretation"] or req["falsifier"]:
            parts = []
            if req["rival_interpretation"]:
                parts.append(f"rival={req['rival_interpretation']}")
            if req["falsifier"]:
                parts.append(f"falsifier={req['falsifier']}")
            rivals.append(f"- {req['id']}: {'; '.join(parts)}")
    if rivals:
        out.append("")
        out.append("## Falsifiers & Rival Interpretations")
        out.extend(rivals)

    req_by_id = {str(r["id"]): r for r in compiled["requirements"]}
    out.append("")
    out.append("## Execution Waves")
    for wave in compiled["waves"]:
        w_num = wave["wave"]
        for rid in wave["requirements"]:
            req = req_by_id[rid]
            status = (
                "ready"
                if req["effective_blocked_by"] is None
                else f"blocked:{req['effective_blocked_by']}"
            )
            deps = f" deps:{','.join(req['depends_on'])}" if req["depends_on"] else ""
            checks = ", ".join(
                f"{c}({req['check_kinds'][c]})" if c in req["check_kinds"] else c
                for c in req["checks"]
            )
            skills = ", ".join(req["primary_skills"])
            procs = ", ".join(req["procedures"])
            extras = []
            if req["rollback"]:
                extras.append(f"rollback: {req['rollback']}")
            extra_str = (" | " + " | ".join(extras)) if extras else ""
            out.append(
                f"- W{w_num} {rid} [{req['intent']}/{req['effect']}|{status}]{deps} "
                f"{req['target']} — {req['need']} | accept: {req['accept']} | "
                f"checks: {checks} | skills: {skills} | procedures: {procs}{extra_str}"
            )

    if compiled["lint"]:
        out.append("")
        out.append("## Policy Lint Notes")
        for finding in compiled["lint"]:
            out.append(f"- [{finding['severity']}] {finding['code']}: {finding['message']}")

    out.append("")
    out.append("## Working Pin")
    out.append(render_pin(compiled).rstrip("\n"))
    return "\n".join(out) + "\n"


def render_json(compiled: dict[str, object]) -> dict[str, object]:
    return {
        **compiled,
        "working_pin": render_pin(compiled).rstrip("\n"),
    }


def compile_task(brief: dict[str, object], skill_root: Path | None = None) -> ET.Element:
    return render_xml(compile_brief(brief, skill_root=skill_root))


def has_blockers(compiled: dict[str, object]) -> bool:
    return any(req["effective_blocked_by"] is not None for req in compiled["requirements"])


def check_record(task: dict[str, object] | ET.Element, record: object, root: Path) -> None:
    errors = validate(record, root)
    if errors:
        raise ValueError(errors[0])
    assert isinstance(record, dict)
    if isinstance(task, ET.Element):
        task_goal = task.findtext("goal")
        task_sha = task.get("sha256")
        expected = {
            step.get("id"): sorted(c.text for c in step.findall("check") if c.text is not None)
            for step in task.findall("requirement")
        }
        expected_waves: dict[str, int] = {}
        expected_kinds: dict[str, str] = {}
    else:
        task_goal = str(task["goal"])
        task_sha = str(task["contract_sha256"])
        expected = {str(step["id"]): sorted(step["checks"]) for step in task["requirements"]}
        expected_waves = {str(step["id"]): int(step["wave"]) for step in task["requirements"]}
        expected_kinds = {}
        for step in task["requirements"]:
            for cid, kind in step["check_kinds"].items():
                expected_kinds[cid] = kind

    require(
        record["goal"] == task_goal and record.get("contract_sha256") == task_sha,
        "Evidence belongs to a different or unbound task",
    )
    actual = {r["id"]: sorted(r["checks"]) for r in record["requirements"]}
    require(expected == actual, "Requirements or check assignments changed")

    if expected_waves:
        for r in record["requirements"]:
            if "wave" in r:
                require(
                    r["wave"] == expected_waves[r["id"]],
                    f"{r['id']}: evidence wave {r['wave']} does not match contract wave {expected_waves[r['id']]}",
                )
        if "waves" in record:
            contract_waves = [
                {"wave": w["wave"], "requirements": sorted(w["requirements"])}
                for w in task["waves"]  # type: ignore[index]
            ]
            record_waves = sorted(
                [{"wave": w["wave"], "requirements": sorted(w["requirements"])} for w in record["waves"]],
                key=lambda item: item["wave"],
            )
            require(record_waves == contract_waves, "Evidence waves do not match contract DAG waves")

    if expected_kinds:
        recorded_checks = {c["id"]: c for c in record["checks"]}
        for cid, expected_kind in expected_kinds.items():
            rec_kind = recorded_checks.get(cid, {}).get("check_kind")
            if rec_kind is not None:
                require(
                    rec_kind == expected_kind,
                    f"{cid}: evidence check_kind {rec_kind!r} does not match contract {expected_kind!r}",
                )


def read(path: Path) -> object:
    with path.open(encoding="utf-8-sig") as stream:
        return json.load(stream, object_pairs_hook=unique_object, parse_constant=reject_constant)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compile a PDE task contract (v1 XML or v2 Hybrid Markdown+XML) or verify bound evidence"
    )
    parser.add_argument("brief", type=Path)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--format",
        choices=("auto", "hybrid", "xml", "json"),
        default="auto",
        help="Output format: auto (v1=xml, v2=hybrid), hybrid, xml, or json",
    )
    parser.add_argument(
        "--pin",
        action="store_true",
        help="Emit only the compact compaction-surviving <working_pin> header",
    )
    parser.add_argument(
        "--lint",
        action="store_true",
        help="Enforce static policy & risk linter checks (exit 1 on any lint error)",
    )
    args = parser.parse_args()
    try:
        compiled = compile_brief(read(args.brief))
        if args.lint:
            lint_errors = [f for f in compiled["lint"] if f["severity"] == "error"]
            if lint_errors:
                for err in lint_errors:
                    print(f"[lint:{err['code']}] {err['message']}", file=sys.stderr)
                return 1
        if args.evidence is None:
            if args.pin:
                sys.stdout.buffer.write(render_pin(compiled).encode("utf-8"))
            else:
                fmt = args.format
                if fmt == "auto":
                    fmt = "xml" if compiled["schema_version"] == 1 else "hybrid"
                if fmt == "xml":
                    elem = render_xml(compiled)
                    ET.indent(elem)
                    data = ET.tostring(elem, encoding="utf-8", xml_declaration=True)
                    sys.stdout.buffer.write(data.replace(b"\r", b"&#13;") + b"\n")
                elif fmt == "hybrid":
                    sys.stdout.buffer.write(render_hybrid(compiled).encode("utf-8"))
                else:
                    payload = json.dumps(render_json(compiled), indent=2, ensure_ascii=False)
                    sys.stdout.buffer.write((payload + "\n").encode("utf-8"))
        if has_blockers(compiled):
            print("Unresolved requirement. Reconcile before completion.", file=sys.stderr)
            return 2
        if args.evidence is not None:
            check_record(compiled, read(args.evidence), args.root)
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
