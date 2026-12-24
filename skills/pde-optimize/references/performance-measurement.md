# Application Performance & Comparable Measurement

## 1. Define the Optimization Problem
Signals: metric, percentile, p50, p95, p99, RSS, allocations, objective, trade-off
Path signals: bench*, perf*, *.py, *.rs, *.go, *.js

Name exact metric and units (p50/p95/p99, throughput, CPU, RSS, allocs/op, startup, size), workload skew, concurrency, runtime versions, and cold/warm state. Correctness, authz, durability, and compat constrain all candidates. Reject CPU wins hurting p99, GC pauses, or RAM. Never claim global optimality; stop at plateau.

## 2. Performance-Aware Generation
Signals: Big-O, data structure, hot path, copies, serialization, cost reasoning
Path signals: src/*, *.py, *.rs, *.go, *.ts

Account for scale, skew, allocations, and copies during feature design. Avoid hot-path scans, conversions, and locks while keeping cold paths readable. Treat Big-O estimates as hypotheses until measured.

## 3. Systematic Bottleneck Triage
Signals: bottleneck, profile, flamegraph, EXPLAIN, USE, RED, Bentley, Roofline
Path signals: *query*, *sql*, *bench*, *profile*

Trace `workload -> critical path -> resource cost -> owner -> consumers` via profiles, flamegraphs, `EXPLAIN (ANALYZE, BUFFERS)`, or alloc traces.

### Brendan Gregg's USE Method (Resources)
Check CPU, memory, disk, network, and pools: **Utilization** (% busy), **Saturation** (queued work), **Errors** (drops/timeouts).

### Tom Wilkie's RED Method (Request-Driven Services)
Check request/RPC/queue paths: **Rate** (offered vs achieved req/s), **Errors** (rate/ratio), **Duration** (p50/p95/p99/max—never mean alone).

### Jon Bentley's Hierarchy of Optimization
Work top-down: (1) eliminate redundant work/I/O, (2) improve algorithms & SQL indexes preserving tie-breaking, (3) cut copies, heap churn, regex recompiles, and unbounded pools, (4) shorten locks & unblock async loops, (5) tune JIT/compiler last.

### Roofline Triage
Compare ops/byte against compute vs memory-bandwidth ceilings to select hypotheses. Route TMAM, 128B false sharing, weak-memory atomics, SIMD, or `io_uring` to `pde-systems`.

### Guard Against Local Optimizations Hurting Global Paths
Verify global impact: excess inlining bloats L1i; added threads add contention; unbounded pools leak RAM; unscoped caches break tenant/revocation isolation.

## 4. Compiler & Runtime Probes
Signals: compiler flags, JIT, deoptimization, flamegraph, escape trace, march=native
Path signals: Cargo.toml, pyproject.toml, Makefile, CMakeLists.txt

Verify compiler/runtime flags from docs. Match probes to suspected bottlenecks (query plans, flamegraphs, alloc/GC/JIT logs, opt remarks). Report build, startup, size, and portability costs; ban UB and `-march=native` on heterogeneous fleets.

## 5. Comparable A/B Measurement Protocol
Signals: A/B benchmark, interleaving, warmup, black_box, coordinated omission, open-loop, t_sched
Path signals: bench*, *benchmark*, perf/*

1. **Provenance:** Commit/SHA-256, command, versions, flags, CPU/OS, seed, sizes, concurrency, cold/warm state.
2. **Representative builds:** Never compare debug baseline vs optimized candidate.
3. **Equivalence first:** Verify exact outputs on realistic/skewed inputs; defeat DCE via checksum sinks/`black_box`.
4. **Honest lifecycle:** Disclose setup, indexing, serialization, and cleanup inside vs outside timing.
5. **Warmup & cold:** Warm JIT/caches for steady state; measure cold startup separately.
6. **Interleave matched pairs:** Alternate `A/B`, `B/A` rounds (never `10x A` then `10x B`); each round/process is one sample.
7. **Arrival model:** Use open-loop `t_sched` timestamps for independent traffic (no coordinated omission); ensure >100 independent samples for p99.

### Exact Speedup and Percentage Math
- `lower_is_better`: `ratio = baseline / candidate`; `pct_reduction = (1 - 1 / ratio) * 100`.
- `higher_is_better`: `ratio = candidate / baseline`; `pct_improvement = (ratio - 1) * 100`.
- Require positive finite numbers; never extrapolate past tested scale/hardware.

## 6. Statistical Gating with `compare_bench.py`
Signals: compare_bench, wilcoxon, bootstrap, suite, min_effect_pct, regression gate
Path signals: *bench*.json, *compare_bench.py

```sh
python <pde-root>/skills/proof-driven-engineering/scripts/compare_bench.py bench_ab.json --json --fail-on-regression
python <pde-root>/skills/proof-driven-engineering/scripts/compare_bench.py bench_ab.json --require-improvement
python <pde-root>/skills/proof-driven-engineering/scripts/compare_bench.py --suite suite_ab.json --json
```

Single-record JSON:
```json
{"schema_version":1,"metric":"rollup_latency","unit":"ms","direction":"lower_is_better","paired":true,"min_effect_pct":5.0,"baseline":{"label":"base","samples":[48.2,47.9,48.5,48.1,48.4,48.0,48.3]},"candidate":{"label":"cand","samples":[11.4,11.2,11.5,11.3,11.4,11.2,11.5]}}
```

Multi-task `--suite` JSON (>= 2 tasks, or pass multiple single-record files):
```json
{"schema_version":1,"suite":"core","min_effect_pct":2.0,"tasks":[{"id":"t1","metric":"lat","unit":"ms","direction":"lower_is_better","paired":true,"baseline":{"samples":[12.1,12.0,12.2,12.1,12.0]},"candidate":{"samples":[8.4,8.3,8.5,8.4,8.3]}},{"id":"t2","metric":"lat","unit":"ms","direction":"lower_is_better","paired":true,"baseline":{"samples":[25.0,24.8,25.1,24.9,25.2]},"candidate":{"samples":[18.1,18.0,18.2,18.1,18.0]}}]}
```

Use `paired: true` only for matched interleaved pairs (median of pair ratios, bootstrap 95% CI, paired Wilcoxon `wilcoxon_w`/`wilcoxon_p_approx`; unpaired uses Mann-Whitney U). `--suite` reports per-task medians, geomean speedup + 95% CI, and exact sign test. Keep simpler baseline on `INDISTINGUISHABLE_FROM_NOISE`. Verdicts check recorded samples only—never output equivalence or isolation.

## 7. Mechanism-Specific Challenge Matrix
Signals: mechanism challenge, cache, lock-free, arena, SIMD, WAL, numeric, index, retry
Path signals: cache*, lock*, pool*, simd*, db/*

| Mechanism | Mandatory Verification Challenge |
| --- | --- |
| **Cache / Memoization** | Hit-time authz, tenant/scope keys, write/revocation invalidation, bounded eviction, stampede control |
| **Parallelism / Async** | Ordering, cancellation/timeout cleanup, bounded concurrency, lock contention, USL scaling |
| **Lock-free / Atomics** | ARM64/RISC-V + x86 happens-before, 128B padding, ABA/reclamation, bounded retries, Miri/Loom/TSan |
| **Pool / Arena / Zero-copy** | Lifetime, aliasing, zeroing between requests, peak retention, UAF |
| **Native / SIMD / Unsafe** | Fleet ISA, runtime dispatch + scalar fallback, AVX-512 downclock, safe tails, scalar oracle |
| **I/O / Storage / WAL** | Honest `fsync`, checksums, short reads/`EINTR`, `O_DIRECT` align, backpressure |
| **Numeric Optimization** | Overflow, rounding (`Decimal`/cents), NaN/Inf, determinism, hidden libcalls |
| **Index / Materialized View** | Source of truth, write amp, lag, rebuild cost, storage, migration |
| **Retry / Batching** | Idempotency keys, duplicate effects, deadlines, retry storms, shutdown flush |

## Primary References
Signals: references, USE, RED, Bentley, Roofline, Mytkowicz, Coordinated Omission

- [Brendan Gregg: USE Method](https://www.brendangregg.com/usemethod.html)
- [Tom Wilkie: RED Method](https://grafana.com/blog/2018/08/02/the-red-method-how-to-instrument-your-services/)
- [Jon Bentley: Writing Efficient Programs](https://dl.acm.org/doi/book/10.5555/578130)
- [Williams et al.: Roofline Model](https://dl.acm.org/doi/10.1145/1498765.1498785)
- [Mytkowicz et al.: Producing Wrong Data](https://doi.org/10.1145/1508244.1508275)
- [Gil Tene: HdrHistogram & Coordinated Omission](https://github.com/HdrHistogram/HdrHistogram)
