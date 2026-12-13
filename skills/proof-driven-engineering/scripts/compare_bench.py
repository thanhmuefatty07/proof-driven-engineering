import argparse
import json
import math
import random
import statistics
import sys
from pathlib import Path

VALID_DIRECTIONS = ("lower_is_better", "higher_is_better")
DEFAULT_BOOTSTRAP_ITERS = 2000
DEFAULT_SEED = 0x5EEDBEEF


def is_real_number(value: object) -> bool:
    try:
        return type(value) in (int, float) and math.isfinite(float(value))
    except OverflowError:
        return False


def quantile(sorted_values: list[float], p: float) -> float:
    n = len(sorted_values)
    if n == 1:
        return sorted_values[0]
    pos = (n - 1) * p
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_values[lo]
    frac = pos - lo
    return sorted_values[lo] * (1.0 - frac) + sorted_values[hi] * frac


def summarize(samples: list[float]) -> dict[str, float | int]:
    ordered = sorted(samples)
    med = quantile(ordered, 0.50)
    q1 = quantile(ordered, 0.25)
    q3 = quantile(ordered, 0.75)
    abs_devs = sorted(abs(x - med) for x in ordered)
    mad = quantile(abs_devs, 0.50)
    return {
        "n": len(ordered),
        "min": ordered[0],
        "median": med,
        "mean": statistics.fmean(ordered),
        "iqr": q3 - q1,
        "mad": mad,
        "p95": quantile(ordered, 0.95),
        "p99": quantile(ordered, 0.99),
        "max": ordered[-1],
    }


def cliffs_delta(baseline: list[float], candidate: list[float], direction: str) -> float:
    wins = 0
    losses = 0
    for b in baseline:
        for c in candidate:
            if direction == "lower_is_better":
                if b > c:
                    wins += 1
                elif b < c:
                    losses += 1
            else:
                if c > b:
                    wins += 1
                elif c < b:
                    losses += 1
    return (wins - losses) / (len(baseline) * len(candidate))


def mann_whitney_u(baseline: list[float], candidate: list[float]) -> tuple[float, float]:
    n1 = len(baseline)
    n2 = len(candidate)
    combined = [(val, 0) for val in baseline] + [(val, 1) for val in candidate]
    combined.sort(key=lambda item: item[0])
    total = n1 + n2
    rank_sum_1 = 0.0
    tie_correction = 0.0
    i = 0
    while i < total:
        j = i + 1
        while j < total and combined[j][0] == combined[i][0]:
            j += 1
        count = j - i
        avg_rank = 0.5 * ((i + 1) + j)
        for k in range(i, j):
            if combined[k][1] == 0:
                rank_sum_1 += avg_rank
        if count > 1:
            tie_correction += (count ** 3 - count)
        i = j
    u1 = rank_sum_1 - (n1 * (n1 + 1)) / 2.0
    u2 = n1 * n2 - u1
    u = min(u1, u2)
    mean_u = (n1 * n2) / 2.0
    if total <= 1:
        return u, 1.0
    var_u = (n1 * n2 / 12.0) * ((total + 1) - tie_correction / (total * (total - 1)))
    if var_u <= 0.0:
        return u, 1.0
    z = abs(u - mean_u) / math.sqrt(var_u)
    p_value = math.erfc(z / math.sqrt(2.0))
    return u, p_value


def wilcoxon_signed_rank(
    baseline: list[float], candidate: list[float], direction: str
) -> tuple[float, float]:
    diffs = [
        (b - c) if direction == "lower_is_better" else (c - b)
        for b, c in zip(baseline, candidate)
    ]
    nonzero = [(abs(d), 1 if d > 0.0 else -1) for d in diffs if d != 0.0]
    n_eff = len(nonzero)
    if n_eff == 0:
        return 0.0, 1.0
    nonzero.sort(key=lambda item: item[0])
    w_plus = 0.0
    w_minus = 0.0
    tie_correction = 0.0
    i = 0
    while i < n_eff:
        j = i + 1
        while j < n_eff and nonzero[j][0] == nonzero[i][0]:
            j += 1
        count = j - i
        avg_rank = 0.5 * ((i + 1) + j)
        for k in range(i, j):
            if nonzero[k][1] > 0:
                w_plus += avg_rank
            else:
                w_minus += avg_rank
        if count > 1:
            tie_correction += (count ** 3 - count)
        i = j
    w_stat = min(w_plus, w_minus)
    mean_w = n_eff * (n_eff + 1) / 4.0
    var_w = (n_eff * (n_eff + 1) * (2 * n_eff + 1)) / 24.0 - tie_correction / 48.0
    if var_w <= 0.0:
        return w_stat, 1.0
    z = max(0.0, abs(w_stat - mean_w) - 0.5) / math.sqrt(var_w)
    p_value = min(1.0, max(0.0, math.erfc(z / math.sqrt(2.0))))
    return w_stat, p_value


def exact_binomial_sign_test(better: int, worse: int) -> float:
    n = better + worse
    if n <= 0:
        return 1.0
    k = min(better, worse)
    tail = sum(math.comb(n, i) for i in range(k + 1))
    return min(1.0, (2.0 * tail) / float(1 << n))


def bootstrap_ratio_ci(
    baseline: list[float],
    candidate: list[float],
    direction: str,
    paired: bool,
    iterations: int,
    seed: int = DEFAULT_SEED,
) -> tuple[float, float]:
    rng = random.Random(seed)
    ratios: list[float] = []
    if paired:
        n = len(baseline)
        if direction == "lower_is_better":
            pair_ratios = [b / c for b, c in zip(baseline, candidate)]
        else:
            pair_ratios = [c / b for b, c in zip(baseline, candidate)]
        for _ in range(iterations):
            draw = sorted(pair_ratios[rng.randrange(n)] for _ in range(n))
            ratios.append(quantile(draw, 0.50))
    else:
        n1 = len(baseline)
        n2 = len(candidate)
        for _ in range(iterations):
            b_draw = sorted(baseline[rng.randrange(n1)] for _ in range(n1))
            c_draw = sorted(candidate[rng.randrange(n2)] for _ in range(n2))
            b_med = quantile(b_draw, 0.50)
            c_med = quantile(c_draw, 0.50)
            ratios.append(b_med / c_med if direction == "lower_is_better" else c_med / b_med)
    ratios.sort()
    return quantile(ratios, 0.025), quantile(ratios, 0.975)


def bootstrap_geomean_ci(
    task_ratios: list[float],
    iterations: int,
    seed: int = DEFAULT_SEED,
) -> tuple[float, float]:
    rng = random.Random(seed)
    log_ratios = [math.log(r) for r in task_ratios]
    m = len(log_ratios)
    draws: list[float] = []
    for _ in range(iterations):
        total = 0.0
        for _ in range(m):
            total += log_ratios[rng.randrange(m)]
        draws.append(math.exp(total / m))
    draws.sort()
    return quantile(draws, 0.025), quantile(draws, 0.975)


def validate_record(record: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(record, dict):
        return ["Benchmark record must be a JSON object"]
    if type(record.get("schema_version")) is not int or record["schema_version"] != 1:
        errors.append("schema_version must be integer 1")
    for field in ("metric", "unit"):
        val = record.get(field)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"{field} must be a nonempty string")
    direction = record.get("direction")
    if direction not in VALID_DIRECTIONS:
        errors.append(f"direction must be one of {VALID_DIRECTIONS}")
    paired = record.get("paired", False)
    if type(paired) is not bool:
        errors.append("paired must be a boolean when provided")
    min_effect_pct = record.get("min_effect_pct", 2.0)
    if not is_real_number(min_effect_pct) or float(min_effect_pct) < 0.0:
        errors.append("min_effect_pct must be a finite number >= 0")

    arm_lengths: dict[str, int] = {}
    for arm_name in ("baseline", "candidate"):
        arm = record.get(arm_name)
        if not isinstance(arm, dict):
            errors.append(f"{arm_name} must be an object with samples")
            continue
        arm_unit = arm.get("unit")
        if arm_unit is not None and arm_unit != record.get("unit"):
            errors.append(f"{arm_name}.unit does not match top-level unit")
        samples = arm.get("samples")
        if not isinstance(samples, list) or len(samples) < 3:
            errors.append(f"{arm_name}.samples must contain at least 3 numeric values")
            continue
        bad = [s for s in samples if not is_real_number(s) or float(s) <= 0.0]
        if bad:
            errors.append(f"{arm_name}.samples must contain only finite numbers > 0")
            continue
        arm_lengths[arm_name] = len(samples)

    if paired is True and len(arm_lengths) == 2 and arm_lengths["baseline"] != arm_lengths["candidate"]:
        errors.append("paired comparison requires equal baseline and candidate sample counts")
    return errors


def _normalize_suite_task(
    raw_task: object, defaults: dict[str, object], index: int
) -> tuple[str, dict[str, object], list[str]]:
    if not isinstance(raw_task, dict):
        return f"task-{index + 1}", {}, [f"tasks[{index}] must be a JSON object"]
    task_id = raw_task.get("id") or raw_task.get("task") or raw_task.get("metric") or f"task-{index + 1}"
    if not isinstance(task_id, str) or not task_id.strip():
        return f"task-{index + 1}", {}, [f"tasks[{index}] requires a nonempty string id"]
    merged = {
        "schema_version": raw_task.get("schema_version", defaults.get("schema_version", 1)),
        "metric": raw_task.get("metric", defaults.get("metric")),
        "unit": raw_task.get("unit", defaults.get("unit")),
        "direction": raw_task.get("direction", defaults.get("direction")),
        "paired": raw_task.get("paired", defaults.get("paired", False)),
        "min_effect_pct": raw_task.get("min_effect_pct", defaults.get("min_effect_pct", 2.0)),
        "baseline": raw_task.get("baseline"),
        "candidate": raw_task.get("candidate"),
    }
    task_errors = [f"{task_id}: {err}" for err in validate_record(merged)]
    return task_id, merged, task_errors


def validate_suite(record: object) -> list[str]:
    errors: list[str] = []
    if not isinstance(record, dict):
        return ["Suite record must be a JSON object"]
    if type(record.get("schema_version")) is not int or record["schema_version"] != 1:
        errors.append("schema_version must be integer 1")
    suite_name = record.get("suite", "benchmark-suite")
    if not isinstance(suite_name, str) or not suite_name.strip():
        errors.append("suite must be a nonempty string when provided")
    if "direction" in record and record["direction"] not in VALID_DIRECTIONS:
        errors.append(f"direction must be one of {VALID_DIRECTIONS}")
    min_effect_pct = record.get("min_effect_pct", 2.0)
    if not is_real_number(min_effect_pct) or float(min_effect_pct) < 0.0:
        errors.append("min_effect_pct must be a finite number >= 0")
    tasks = record.get("tasks")
    if not isinstance(tasks, list) or len(tasks) < 2:
        return errors + ["tasks must be a list of at least 2 benchmark tasks"]
    seen_ids: set[str] = set()
    for idx, raw_task in enumerate(tasks):
        tid, _, task_errors = _normalize_suite_task(raw_task, record, idx)
        if tid in seen_ids:
            errors.append(f"Duplicate task id in suite: {tid}")
        seen_ids.add(tid)
        errors.extend(task_errors)
    return errors


def _gate_verdict(
    ci_low: float, ci_high: float, min_effect_pct: float, lower_is_better: bool
) -> str:
    fraction = min_effect_pct / 100.0
    if lower_is_better:
        improve_floor = 1.0 / (1.0 - fraction) if fraction < 1.0 else math.inf
        regress_ceiling = 1.0 / (1.0 + fraction)
    else:
        improve_floor = 1.0 + fraction
        regress_ceiling = 1.0 - fraction
    if ci_low > 1.0 and ci_low >= improve_floor:
        return "SIGNIFICANT_IMPROVEMENT"
    if ci_high < 1.0 and ci_high <= regress_ceiling:
        return "SIGNIFICANT_REGRESSION"
    return "INDISTINGUISHABLE_FROM_NOISE"


def compare(record: dict[str, object], bootstrap_iters: int = DEFAULT_BOOTSTRAP_ITERS) -> dict[str, object]:
    direction = str(record["direction"])
    paired = bool(record.get("paired", False))
    min_effect_pct = float(record.get("min_effect_pct", 2.0))
    base_arm = record["baseline"]
    cand_arm = record["candidate"]
    assert isinstance(base_arm, dict) and isinstance(cand_arm, dict)
    base_samples = [float(x) for x in base_arm["samples"]]
    cand_samples = [float(x) for x in cand_arm["samples"]]

    base_stats = summarize(base_samples)
    cand_stats = summarize(cand_samples)
    lower = direction == "lower_is_better"
    if paired:
        pairs = zip(base_samples, cand_samples)
        ratios = sorted(b / c if lower else c / b for b, c in pairs)
        speedup_ratio = quantile(ratios, 0.50)
    else:
        base_med = float(base_stats["median"])
        cand_med = float(cand_stats["median"])
        speedup_ratio = base_med / cand_med if lower else cand_med / base_med

    def improvement(ratio: float) -> float:
        if not math.isfinite(ratio) or ratio <= 0:
            raise ValueError("Unrepresentable ratio")
        return (1.0 - 1.0 / ratio if lower else ratio - 1.0) * 100.0

    pct_improvement = improvement(speedup_ratio)
    ci_low, ci_high = bootstrap_ratio_ci(
        base_samples, cand_samples, direction, paired, bootstrap_iters
    )
    delta = cliffs_delta(base_samples, cand_samples, direction)
    if paired:
        u_stat, p_val = None, None
        w_stat, w_p_val = wilcoxon_signed_rank(base_samples, cand_samples, direction)
    else:
        u_stat, p_val = mann_whitney_u(base_samples, cand_samples)
        w_stat, w_p_val = None, None

    if not all(math.isfinite(x) for x in (pct_improvement, improvement(ci_low), improvement(ci_high))):
        raise ValueError("Unrepresentable change")
    verdict = _gate_verdict(ci_low, ci_high, min_effect_pct, lower)

    warnings: list[str] = []
    if min(len(base_samples), len(cand_samples)) < 7:
        warnings.append("Fewer than 7 samples per arm; statistical power for small effects is limited.")

    return {
        "schema_version": 1,
        "metric": record["metric"],
        "unit": record["unit"],
        "direction": direction,
        "paired": paired,
        "min_effect_pct": min_effect_pct,
        "baseline": {
            "label": base_arm.get("label", "baseline"),
            **base_stats,
        },
        "candidate": {
            "label": cand_arm.get("label", "candidate"),
            **cand_stats,
        },
        "speedup_ratio": speedup_ratio,
        "paired_median_ratio": speedup_ratio if paired else None,
        "estimand": "median_of_pair_ratios" if paired else "ratio_of_medians",
        "pct_improvement": pct_improvement,
        "bootstrap_95ci": [ci_low, ci_high],
        "bootstrap_iters": bootstrap_iters,
        "cliffs_delta": delta,
        "mann_whitney_u": u_stat,
        "mann_whitney_p_approx": p_val,
        "wilcoxon_w": w_stat,
        "wilcoxon_p_approx": w_p_val,
        "verdict": verdict,
        "warnings": warnings,
        "disclaimer": (
            "Statistical comparison computed over recorded samples; hardware isolation, "
            "output equivalence, and execution provenance are not attested by this script."
        ),
    }


def compare_suite(
    suite_record: dict[str, object], bootstrap_iters: int = DEFAULT_BOOTSTRAP_ITERS
) -> dict[str, object]:
    min_effect_pct = float(suite_record.get("min_effect_pct", 2.0))
    suite_name = str(suite_record.get("suite", "benchmark-suite"))
    raw_tasks = suite_record["tasks"]
    assert isinstance(raw_tasks, list)

    task_summaries: list[dict[str, object]] = []
    task_ratios: list[float] = []
    directions_seen: set[str] = set()
    tasks_better = 0
    tasks_worse = 0
    tasks_tied = 0

    for idx, raw_task in enumerate(raw_tasks):
        tid, normalized, errs = _normalize_suite_task(raw_task, suite_record, idx)
        if errs:
            raise ValueError(errs[0])
        res = compare(normalized, bootstrap_iters=bootstrap_iters)
        ratio = float(res["speedup_ratio"])
        if not math.isfinite(ratio) or ratio <= 0.0:
            raise ValueError(f"{tid}: unrepresentable speedup ratio")
        task_ratios.append(ratio)
        directions_seen.add(str(res["direction"]))
        if abs(ratio - 1.0) <= 1e-12:
            tasks_tied += 1
        elif ratio > 1.0:
            tasks_better += 1
        else:
            tasks_worse += 1
        base_summary = res["baseline"]
        cand_summary = res["candidate"]
        assert isinstance(base_summary, dict) and isinstance(cand_summary, dict)
        task_summaries.append(
            {
                "id": tid,
                "metric": res["metric"],
                "unit": res["unit"],
                "direction": res["direction"],
                "paired": res["paired"],
                "baseline_median": base_summary["median"],
                "candidate_median": cand_summary["median"],
                "speedup_ratio": ratio,
                "pct_improvement": res["pct_improvement"],
                "bootstrap_95ci": res["bootstrap_95ci"],
                "verdict": res["verdict"],
            }
        )

    geomean_ratio = math.exp(statistics.fmean(math.log(r) for r in task_ratios))
    ci_low, ci_high = bootstrap_geomean_ci(task_ratios, bootstrap_iters)
    sign_p = exact_binomial_sign_test(tasks_better, tasks_worse)

    suite_direction = next(iter(directions_seen)) if len(directions_seen) == 1 else "mixed"
    lower_only = suite_direction == "lower_is_better"
    geomean_pct = (1.0 - 1.0 / geomean_ratio if lower_only else geomean_ratio - 1.0) * 100.0
    if not all(math.isfinite(x) for x in (geomean_ratio, geomean_pct, ci_low, ci_high)):
        raise ValueError("Unrepresentable suite aggregate")
    verdict = _gate_verdict(ci_low, ci_high, min_effect_pct, lower_only)

    warnings: list[str] = []
    if len(task_summaries) < 5:
        warnings.append(
            "Fewer than 5 tasks in suite; task-level bootstrap CI and sign test have limited statistical power."
        )

    return {
        "schema_version": 1,
        "mode": "suite",
        "suite": suite_name,
        "direction": suite_direction,
        "min_effect_pct": min_effect_pct,
        "task_count": len(task_summaries),
        "tasks": task_summaries,
        "geomean_speedup_ratio": geomean_ratio,
        "geomean_pct_improvement": geomean_pct,
        "geomean_bootstrap_95ci": [ci_low, ci_high],
        "bootstrap_iters": bootstrap_iters,
        "tasks_better": tasks_better,
        "tasks_worse": tasks_worse,
        "tasks_tied": tasks_tied,
        "sign_test_p_exact": sign_p,
        "verdict": verdict,
        "warnings": warnings,
        "disclaimer": (
            "Suite-level geometric mean and exact sign test computed over per-task medians/ratios; "
            "hardware isolation, output equivalence, and execution provenance are not attested by this script."
        ),
    }


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    raise ValueError("Nonstandard JSON constant")


def _load_json(path: Path) -> object:
    with path.open(encoding="utf-8-sig") as stream:
        return json.load(stream, object_pairs_hook=unique_object, parse_constant=reject_constant)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Statistical A/B benchmark comparator with nonparametric CI, paired Wilcoxon, and --suite aggregation"
    )
    parser.add_argument("records", type=Path, nargs="+")
    parser.add_argument("--suite", action="store_true", help="Aggregate a multi-task benchmark suite")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--bootstrap-iters", type=int, default=DEFAULT_BOOTSTRAP_ITERS)
    parser.add_argument("--fail-on-regression", action="store_true")
    parser.add_argument("--require-improvement", action="store_true")
    args = parser.parse_args()

    if args.bootstrap_iters < 200:
        print("bootstrap-iters must be >= 200", file=sys.stderr)
        return 1

    if not args.suite and len(args.records) != 1:
        print("Pass a single record file, or use --suite for multiple task files", file=sys.stderr)
        return 1

    try:
        if args.suite:
            if len(args.records) == 1:
                suite_record = _load_json(args.records[0])
            else:
                loaded_tasks: list[dict[str, object]] = []
                min_effects: list[float] = []
                for path in args.records:
                    rec = _load_json(path)
                    if not isinstance(rec, dict):
                        raise ValueError(f"{path}: expected JSON object")
                    entry = dict(rec)
                    entry.setdefault("id", str(rec.get("task") or path.stem))
                    if is_real_number(rec.get("min_effect_pct", 2.0)):
                        min_effects.append(float(rec.get("min_effect_pct", 2.0)))
                    loaded_tasks.append(entry)
                suite_record = {
                    "schema_version": 1,
                    "suite": "multi-file-suite",
                    "min_effect_pct": min_effects[0] if min_effects else 2.0,
                    "tasks": loaded_tasks,
                }
        else:
            record = _load_json(args.records[0])
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Benchmark record unavailable or invalid ({type(exc).__name__})", file=sys.stderr)
        return 1

    if args.suite:
        errors = validate_suite(suite_record)
        if errors:
            for error in errors:
                print(error, file=sys.stderr)
            return 1
        assert isinstance(suite_record, dict)
        try:
            result = compare_suite(suite_record, bootstrap_iters=args.bootstrap_iters)
            serialized = json.dumps(result, indent=2, allow_nan=False)
        except (ArithmeticError, ValueError) as exc:
            print(f"Comparison out of range ({type(exc).__name__})", file=sys.stderr)
            return 1
        if args.json:
            print(serialized)
        else:
            ci = result["geomean_bootstrap_95ci"]
            print(
                f"suite [{result['suite']}] ({result['task_count']} tasks, {result['direction']}): "
                f"{result['verdict']}"
            )
            for task in result["tasks"]:
                print(
                    f"  - {task['id']}: base_med={task['baseline_median']:.4g} "
                    f"cand_med={task['candidate_median']:.4g} "
                    f"ratio={task['speedup_ratio']:.4f}x ({task['pct_improvement']:+.2f}%) "
                    f"[{task['verdict']}]"
                )
            print(
                f"  geomean={result['geomean_speedup_ratio']:.4f}x "
                f"({result['geomean_pct_improvement']:+.2f}%) "
                f"95%CI=[{ci[0]:.4f}x, {ci[1]:.4f}x] "
                f"sign_test={result['tasks_better']}/{result['tasks_worse']}/{result['tasks_tied']} "
                f"(p={result['sign_test_p_exact']:.4g})"
            )
            for warn in result["warnings"]:
                print(f"  warning: {warn}")
            print(f"  note: {result['disclaimer']}")
    else:
        errors = validate_record(record)
        if errors:
            for error in errors:
                print(error, file=sys.stderr)
            return 1
        assert isinstance(record, dict)
        try:
            result = compare(record, bootstrap_iters=args.bootstrap_iters)
            serialized = json.dumps(result, indent=2, allow_nan=False)
        except (ArithmeticError, ValueError) as exc:
            print(f"Comparison out of range ({type(exc).__name__})", file=sys.stderr)
            return 1
        if args.json:
            print(serialized)
        else:
            ci = result["bootstrap_95ci"]
            base = result["baseline"]
            cand = result["candidate"]
            print(
                f"{result['metric']} ({result['unit']}, {result['direction']}, "
                f"{'paired' if result['paired'] else 'unpaired'}): {result['verdict']}"
            )
            print(
                f"  baseline  [{base['label']}]: n={base['n']} median={base['median']:.4g} "
                f"iqr={base['iqr']:.4g} mad={base['mad']:.4g} p99={base['p99']:.4g}"
            )
            print(
                f"  candidate [{cand['label']}]: n={cand['n']} median={cand['median']:.4g} "
                f"iqr={cand['iqr']:.4g} mad={cand['mad']:.4g} p99={cand['p99']:.4g}"
            )
            if result["paired"]:
                rank = (
                    f" wilcoxon_w={result['wilcoxon_w']:.4g} "
                    f"wilcoxon_p={result['wilcoxon_p_approx']:.4g}"
                )
            else:
                rank = f" mwu_p={result['mann_whitney_p_approx']:.4g}"
            print(
                f"  {result['estimand']} speedup={result['speedup_ratio']:.4f}x ({result['pct_improvement']:+.2f}%) "
                f"95%CI=[{ci[0]:.4f}x, {ci[1]:.4f}x] marginal_cliffs_delta={result['cliffs_delta']:+.3f}{rank}"
            )
            for warn in result["warnings"]:
                print(f"  warning: {warn}")
            print(f"  note: {result['disclaimer']}")

    verdict = result["verdict"]
    if args.require_improvement and verdict != "SIGNIFICANT_IMPROVEMENT":
        return 2
    if args.fail_on_regression and verdict == "SIGNIFICANT_REGRESSION":
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
