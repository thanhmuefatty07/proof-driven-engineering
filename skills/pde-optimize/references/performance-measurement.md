# Application Performance & Comparable Measurement

Use this reference alongside `pde-optimize` to define optimization problems cleanly, triage bottlenecks systematically, challenge risky optimization mechanisms, and run statistically rigorous A/B benchmarks.

## 1. Define the Optimization Problem

Name the actual outcome: throughput, latency at a stated percentile (p50, p95, p99), CPU time, peak memory (RSS/heap), allocations per operation, startup time, energy, binary/bundle size, or infrastructure cost. Record units and distinguish primary objectives from hard constraints. Establish workload size and skew, concurrency, platform/runtime versions, deployment environment, and data ownership. If no target metric is given, infer the relevant metric from the request and disclose the assumption; ask when competing objectives would change the architecture.

Correctness, authorization, privacy, durability, and backwards compatibility bound the feasible candidate set. Within that set, optimize the requested objective:
- If lower CPU time causes unacceptable p99 tail latency, GC pauses, or memory retention, it is not a win.
- Multiple conflicting objectives require an explicit trade-off comparison rather than a hidden composite score.
- Report the fastest feasible candidate tested for the measured workload; never claim a global optimum.
- Keep the best feasible measured candidate, rejected alternatives, uncertainty, and remaining limits explicit. Continue tuning only when a concrete supported candidate or discriminating probe could materially improve the outcome; stop speculative tuning once evidence plateaus.

## 2. Performance-Aware Generation

Apply cost reasoning during substantive feature implementation, not only after a slowness report. Estimate input scale and skew, execution frequency, algorithmic complexity, memory footprint, and allocations on the expected path. Choose data structures and access patterns that avoid needless copies, conversions, repeated scans, synchronization, and abstraction overhead on hot paths while keeping cold paths simple and readable.

For confirmed performance-critical components, benchmark credible alternatives against the current implementation (or a straightforward, obviously correct reference when building new code). Treat analytical Big-O and cost estimates as hypotheses, never as measured speedup claims.

## 3. Systematic Bottleneck Triage

Trace `workload -> critical path -> resource cost -> owner -> consumers` using profiles, flamegraphs, traces, database `EXPLAIN (ANALYZE, BUFFERS)` plans, allocation/GC profiles, or runtime counters.

### Brendan Gregg's USE Method (Resources)
For every implicated resource (CPU, memory, storage I/O, network, locks/connection pools):
- **Utilization:** Percentage of time the resource actively services work (or capacity consumed for memory/pools).
- **Saturation:** Degree of queued work waiting on an overloaded resource.
- **Errors:** Count and rate of resource errors, retries, timeouts, or drops.

### Tom Wilkie's RED Method (Request-Driven Services)
For request/RPC/queue-driven paths:
- **Rate:** Requests serviced per second (distinguishing offered vs. achieved load).
- **Errors:** Failed requests per second and error ratio.
- **Duration:** Full latency distribution (median, p95, p99, max — never average alone).

### Jon Bentley's Hierarchy of Optimization
Evaluate candidates in descending order of expected leverage, adapting to measured profile evidence:
1. **System Architecture & Workload Elimination:** Eliminate redundant work, unnecessary round trips, duplicate parsing, and speculative fetches; the fastest code is code that never runs.
2. **Algorithmic Asymptotics & Query/Index Design:** Lower complexity class ($O(N^2) \to O(N \log N) \to O(N)$), eliminate N+1 queries, push predicates/aggregations to indexes, and preserve deterministic ordering and tie-breaking.
3. **Data Path, Layout & Allocation Control:** Reduce copies, serialization conversions, heap churn, and GC retention; batch compatible operations; reuse buffers only with clear lifetime ownership and bounded capacity.
4. **Concurrency, Contention & Backpressure:** Shorten critical sections, shard hot locks, offload blocking work from async event loops, and enforce bounded queues.
5. **Runtime, Compiler & Instruction Tuning:** Inspect JIT warmup/deoptimization, optimization remarks, or native kernels only on a confirmed remaining hot path after higher tiers are exhausted.

### Roofline Triage
For compute or memory-streaming kernels with measurable arithmetic intensity (operations per byte transferred), estimate the Roofline ceiling and compare it against observed throughput. Identify whether the bottleneck is compute-bound, memory-bandwidth-bound, or latency/I/O-bound; an upper bound guides hypothesis selection but cannot predict the exact speedup of a code edit. For low-level hardware microarchitecture (TMAM, cache-line false sharing, weak-memory atomics, SIMD, `io_uring`), switch to `pde-systems`.

### Guard Against Local Optimizations Hurting Global Paths
Every hot-path change must serve required semantics or a measured end-to-end cost reduction:
- Excessive inlining can bloat instruction cache (L1i) and worsen throughput.
- Added parallelism can introduce lock contention, context switches, or tail-latency variance.
- Object pooling can retain peak memory indefinitely or leak cross-request state.
- Memoization/caching without full scope keys can leak cross-tenant data or serve revoked access.
- New services, queues, caches, native extensions, or dependencies require concrete measured gain plus explicit accounting for operational complexity, failure modes, and rollback cost.

## 4. Compiler & Runtime Probes

On a confirmed hot path, inspect the real execution environment only when the probe can change a consequential decision:
- Verify compiler/runtime flags, optimization levels, and library versions against authoritative documentation rather than guessing flags.
- Select the targeted probe for the suspected bottleneck: query execution plans, flamegraphs, allocation/escape traces, GC pause logs, JIT compilation/deoptimization logs, or compiler optimization remarks.
- Account for build time, startup time, binary/bundle size, and portability alongside steady-state throughput.
- Never justify a benchmark win with undefined behavior, disabled safety checks, or non-portable `-march=native` builds shipped to heterogeneous fleets.

## 5. Comparable A/B Measurement Protocol

Follow Mytkowicz et al. (ASPLOS 2009) and Gil Tene (Coordinated Omission) to prevent measurement illusions:

1. **Record full provenance:** Source revision/commit or file SHA-256 hashes, exact command, runtime/compiler versions and flags, hardware/CPU/OS, dataset/seed, input sizes, units, concurrency, and cold vs. warm state. Keep sensitive raw outputs in a private/ignored workspace path, never in public logs or tracked repo artifacts.
2. **Use deployment-representative builds:** Account explicitly for any intentional compiler or runtime differences; never compare a debug or instrumented baseline against an optimized candidate.
3. **Verify equivalent work before timing:** Assert bit-exact or contract-equivalent outputs between baseline and candidate on realistic inputs, edge cases, and worst-case skew. Route benchmark outputs into checksum sinks or black-box barriers so dead-code elimination and constant folding cannot erase work.
4. **Account for setup and lifecycle honestly:** Separate one-time fixture construction from per-request timing only when that matches production usage. Include index construction, serialization, cleanup, and amortization costs actually paid on the target path; state explicitly what is inside vs. outside the timed region.
5. **Separate cold and warm phases:** Warm up JIT/cache paths when measuring steady state; measure cold startup and cold-cache latency separately whenever they matter to users.
6. **Control environmental bias and interleave runs:** Control CPU frequency/power state where permitted, keep flags and workload sizes identical, and interleave or counterbalance run order (`A, B, A, B, ...` or randomized matched pairs) rather than running all baseline trials followed by all candidate trials. Do not treat thousands of iterations inside a single process invocation as independent runs.
7. **Match the arrival model for services:** For independently arriving traffic, use an open-loop generator measuring from scheduled arrival time (`t_sched`) to completion so queueing latency is captured without coordinated omission. For closed-loop interactive workloads, state that model and its limits explicitly. Verify sufficient sample support for every reported percentile (e.g., p99 requires well over 100 independent observations). Report offered load, achieved load, errors, timeouts, and drops.

### Exact Speedup and Percentage Math
- For `lower_is_better` (latency, CPU time, memory):
  - `speedup_ratio = baseline / candidate`
  - `pct_reduction = (baseline - candidate) / baseline * 100 = (1 - 1 / speedup_ratio) * 100`
- For `higher_is_better` (throughput, requests/sec):
  - `speedup_ratio = candidate / baseline`
  - `pct_improvement = (candidate - baseline) / baseline * 100 = (speedup_ratio - 1) * 100`
- Preserve units, require strictly positive finite values, and never extrapolate beyond tested scale or hardware.

## 6. Statistical Gating with `compare_bench.py`

Use `compare_bench.py` (bundled in `scripts/compare_bench.py`) to evaluate recorded A/B benchmark samples reproducibly:

```sh
python scripts/compare_bench.py bench_ab.json --json --fail-on-regression
python scripts/compare_bench.py bench_ab.json --require-improvement
python scripts/compare_bench.py --suite suite_ab.json --json
```

Single-benchmark JSON input:
```json
{
  "schema_version": 1,
  "metric": "rollup_latency",
  "unit": "ms",
  "direction": "lower_is_better",
  "paired": true,
  "min_effect_pct": 5.0,
  "baseline": { "label": "nested_scan", "samples": [48.2, 47.9, 48.5, 48.1, 48.4, 48.0, 48.3] },
  "candidate": { "label": "hash_index", "samples": [11.4, 11.2, 11.5, 11.3, 11.4, 11.2, 11.5] }
}
```

Interpretation rules:
- Set `paired: true` **only** for genuinely matched interleaved observations in matching order. Paired inference computes the median of per-pair speedup ratios, bootstrap 95% CI, and paired **Wilcoxon signed-rank test** (`wilcoxon_w`, `wilcoxon_p_approx`), while unpaired Mann–Whitney U remains `null`.
- Unpaired inference computes the ratio of arm medians, bootstrap 95% CI, and Mann–Whitney U (`mann_whitney_u`, `mann_whitney_p_approx`).
- `min_effect_pct` sets the practical noise floor relative to baseline (e.g., a 10% `lower_is_better` reduction requires the 95% CI lower bound on `speedup_ratio` to exceed both `1.0` and `1 / 0.90`).
- `SIGNIFICANT_IMPROVEMENT`, `SIGNIFICANT_REGRESSION`, and `INDISTINGUISHABLE_FROM_NOISE` are threshold labels over recorded numbers; they do **not** attest sample independence, hardware isolation, output equivalence, or end-to-end service capacity.
- For multi-benchmark suites, `--suite` aggregates per-task medians, geometric mean of task speedup ratios with bootstrap 95% CI, and an exact two-sided binomial sign test (`tasks_better / tasks_worse / tasks_tied`) so one outlier benchmark cannot disguise broad regressions.
- An inconclusive interval (`INDISTINGUISHABLE_FROM_NOISE`) never establishes equivalence; keep the simpler reversible design.

## 7. Mechanism-Specific Challenge Matrix

Before accepting an optimization that introduces a specialized mechanism, verify every corresponding obligation:

| Mechanism | Mandatory Verification Challenge |
| --- | --- |
| **Cache / Memoization** | Complete authorization check on cache hits, tenant/scope key isolation, revocation & invalidation, bounded memory/eviction, stampede control |
| **Parallelism / Async** | Dependency/ordering semantics, cancellation & timeout cleanup, bounded concurrency, lock contention, USL multi-core scaling |
| **Lock-free / Atomics** | Formal happens-before proof on target memory model (ARM64/RISC-V vs. x86-64), false-sharing padding, ABA/reclamation, bounded retries, Miri/Loom/TSan |
| **Pool / Arena / Zero-copy** | Lifetime, aliasing, zeroing/scrubbing between requests, ownership, peak retention, use-after-free |
| **Native / SIMD / Unsafe** | Fleet ISA compatibility, runtime CPUID dispatch + scalar fallback, AVX-512 downclock check, bounds-safe tails, scalar differential oracle |
| **I/O / Storage / WAL** | Honest `fsync`/`fdatasync` durability, checksums preserved, short reads/`EINTR`, sector alignment (`O_DIRECT`), backpressure |
| **Numeric Optimization** | Overflow bounds, rounding mode, precision (`Decimal` / integer cents), NaN/Inf, determinism, hidden compiler libcalls |
| **Index / Materialized View** | Source-of-truth authority, write amplification, consistency lag, rebuild cost, storage footprint, migration path |
| **Retry / Batching** | Idempotency keys, duplicate side effects, deadline budgets, retry storms, ordering, graceful shutdown flush |

## Primary References

- [Brendan Gregg: Systems Performance & The USE Method (2020)](https://www.brendangregg.com/usemethod.html)
- [Tom Wilkie: The RED Method](https://grafana.com/blog/2018/08/02/the-red-method-how-to-instrument-your-services/)
- [Jon Bentley: Writing Efficient Programs (1982)](https://dl.acm.org/doi/book/10.5555/578130)
- [Williams, Waterman & Patterson: Roofline Model (CACM 2009)](https://dl.acm.org/doi/10.1145/1498765.1498785)
- [Mytkowicz et al.: Producing Wrong Data Without Doing Anything Obviously Wrong (ASPLOS 2009)](https://doi.org/10.1145/1508244.1508275)
- [Gil Tene: HdrHistogram & Coordinated Omission](https://github.com/HdrHistogram/HdrHistogram)
