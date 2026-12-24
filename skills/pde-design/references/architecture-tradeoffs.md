# Architecture Trade-Offs and System Modeling

## Outcome-First System Model
Signals: architecture, system model, boundary, source of truth, contract, non-goals
Path signals: docs/*, README.md, *.proto, schema*

Start from user outcome, acceptance criteria, hard constraints, and non-goals. Implementation freedom never alters contracts or widens effects. Map component ownership, sources of truth, public APIs/CLIs/wire formats, and trust/failure boundaries from repo files. Trace affected request paths and callers; state unknowns explicitly.

## Quality-Attribute Scenarios
Signals: quality attribute, SLA, latency budget, consistency, availability, failover
Path signals: *.yaml, *.toml, deploy/*

Convert quality attributes into falsifiable scenarios: **Stimulus** (workload, skew, concurrency, or failure like node loss, timeout, duplicate delivery, revoked token), **Environment** (runtime, hardware, cold/warm, topology), **Response & invariant** (outcome, consistency/durability, errors, budget). Resolve conflicting objectives explicitly.

## Design-Time Cost Modeling
Signals: cost model, complexity, cardinality, hot path, N+1, allocation
Path signals: src/*, *.py, *.rs, *.go, *.ts

Estimate scale, skew, frequency, complexity, allocations, round trips, and locks during design. Label all estimates `INFERRED` until measured via `pde-optimize` or `pde-systems`. Avoid hot-path copies, conversions, and N+1 queries; keep cold paths simple.

## Boundary Selection Without Arbitrary Limits
Signals: module boundary, new service, dependency, ADR, RFC, coupling
Path signals: docs/adr/*, RFC*, pyproject.toml, Cargo.toml, package.json

Draw boundaries around domain ownership and proven failure, security, or scale needs—not pattern names. Prefer local modules. New services, queues, caches, or deps require concrete need/measured gain plus failure modes, ops cost, migration, and rollback. Record key choices in existing repo docs/ADRs.

## Specialized Mechanism Obligations
Signals: cache, lock-free, seqlock, SIMD, arena, pool, WAL, index, retry, idempotency
Path signals: cache*, auth*, lock*, ring*, storage*, db/*

| Mechanism | Mandatory Design Obligation |
| --- | --- |
| Cache / Memoization | Hit-time authz, tenant/scope key isolation, write/revocation invalidation, staleness, bounded eviction, stampede control |
| Parallelism / Concurrency | Ordering, cancellation, bounded backpressure, saturation, race freedom, scaling limits |
| Lock-Free / Atomics / SeqLock | Release/Acquire happens-before (x86 + ARM64/RISC-V), 128B padding, ABA/reclamation, bounded retries, Miri/Loom/TSan |
| Pool / Arena / Zero-Copy | Lifetime ownership, aliasing, zeroing, NUMA locality, retention ceiling, UAF prevention |
| Native / SIMD / Unsafe | Fleet ISA, runtime dispatch + scalar fallback, safe tails, zero UB, scalar differential oracle |
| I/O / Storage / Kernel Bypass | Honest `fsync`, short reads/`EINTR`, `O_DIRECT` alignment, `mmap` fault/TLB costs, backpressure |
| Numeric Optimization | Overflow bounds, exact `Decimal`/int precision, `ROUND_HALF_EVEN`, `NaN`/signed-zero, determinism |
| Index / Materialized State | Source of truth, write amp, lag, online rebuild, growth, zero-downtime migration (`pde-migrate`) |
| Retry / Asynchrony | Idempotency keys, duplicate guard, deadline, bounded retries, out-of-order delivery, graceful shutdown |

## Primary References
Signals: references, architecture, Bentley, USE method

- [Bass, Clements, Kazman: Software Architecture in Practice](https://www.sei.cmu.edu/our-work/publications/)
- [Jon Bentley: Writing Efficient Programs (1982)](https://dl.acm.org/doi/book/10.5555/578130)
- [Brendan Gregg: USE Method](https://www.brendangregg.com/usemethod.html)
