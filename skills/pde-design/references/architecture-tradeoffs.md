# Architecture Trade-Offs and System Modeling

## Outcome-First System Model

Begin with the user's intended result, observable acceptance criteria, hard constraints, and explicit non-goals. Distinguish these from any proposed implementation mechanism. Implementation freedom never authorizes changing the product contract, dropping a constraint, widening external effects, or pursuing a preferred pattern instead of the requested outcome.

Build a compact project-level map from authoritative documentation, entry points, manifests, and relevant code:
- Component responsibilities and dependency direction,
- Single source of truth for each piece of persistent or derived state,
- Public APIs, CLI interfaces, wire formats, and configuration contracts,
- Trust, failure, consistency, and deployment boundaries.

Trace the affected request or data path together with its producers and consumers in depth. Do not claim whole-project understanding from a partial read; keep decision-relevant unknowns explicit. Unaffected subsystems do not need to be loaded file by file.

## Quality-Attribute Scenarios

Translate material quality attributes into concrete, falsifiable scenarios before comparing designs:
- **Stimulus:** Specific workload, input distribution, concurrency level, or failure mode (node loss, timeout, duplicate delivery, partial write, revoked credential).
- **Environment:** Target runtime, hardware/platform, cold vs warm state, and deployment topology.
- **Expected response & invariant:** Exact behavioral outcome, durability/consistency guarantee, error semantics, and resource or latency budget.

Evaluate performance alongside security, availability, consistency, recovery, compatibility, and operational cost. Resolve conflicting objectives explicitly rather than hiding them behind an arbitrary weighted score.

## Design-Time Cost Modeling

Apply cost reasoning during substantive feature design—not only after a performance incident—while treating every estimate strictly as a hypothesis until measured (via `pde-optimize` or `pde-systems`):
- Estimate input cardinality, distribution, execution frequency, algorithmic complexity, allocation churn, network/storage round trips, and synchronization overhead on the expected critical path.
- Choose data layouts and structures that avoid unnecessary copies, conversions, N+1 queries, and abstraction overhead on hot paths; avoid exhaustive tuning on cold setup paths.
- Compare credible implementation alternatives before finalizing performance-critical contracts. Use the current implementation as a baseline when available, or a straightforward correct candidate for new functionality.

## Boundary Selection Without Arbitrary Limits

Select architectural boundaries around domain/data ownership and demonstrated failure, security, or scaling needs—never around pattern names alone:
- Existing local modules are often sufficient.
- Introducing new services, queues, caches, abstractions, languages, or external dependencies requires a concrete requirement or measured gain, accompanied by explicit accounting for new failure modes, operational overhead, migration steps, and rollback paths.
- Allow substantial structural complexity when verified requirements genuinely demand it; never impose an arbitrary file-count or line-count limit that blocks a sound design.
- Record consequential decisions in the repository's existing architectural authority (design doc, RFC, or existing ADR log) rather than creating an ADR for routine edits.

## Specialized Mechanism Obligations

Whenever a design adopts one of the mechanisms below, explicitly address every corresponding obligation in the specification and falsifier set before handing off to implementation:

| Mechanism | Required Design Challenge & Obligation |
| --- | --- |
| Cache / Memoization | Current authorization on cache hits, tenant/scope key isolation, invalidation on write/revocation, staleness bounds, bounded memory/eviction, stampede control |
| Parallelism / Concurrency | Dependency and ordering semantics, cancellation propagation, bounded concurrency/backpressure, saturation behavior, race freedom, multi-core scaling limits |
| Lock-Free / Atomics / SeqLock | Formal memory-ordering justification (`Acquire`/`Release` vs `Relaxed`) across target architectures (x86-64 TSO vs ARM64/RISC-V weak memory), false-sharing padding costs, ABA/reclamation, bounded reader retries, verification via Miri/Loom/TSan |
| Pool / Arena / Zero-Copy | Lifetime ownership, aliasing safety, deterministic initialization, NUMA locality, retention ceiling, use-after-free prevention |
| Native / SIMD / Unsafe | Target CPU/runtime support, runtime feature dispatch + scalar fallback, alignment and page-safe tails, UB avoidance, differential oracle against scalar reference |
| I/O / Storage / Kernel Bypass | Honest durability (`fsync` barriers), short reads/`EINTR`, alignment (`O_DIRECT`), `mmap` fault/TLB costs, bounded backpressure |
| Numeric Optimization | Overflow bounds, exact decimal/integer precision, rounding mode (e.g. `ROUND_HALF_EVEN`), `NaN`/signed-zero handling, determinism, contractual equivalence |
| Index / Materialized State | Source of truth, write amplification, consistency lag, online rebuild, storage growth, zero-downtime migration (route rollout to `pde-migrate`) |
| Retry / Asynchrony | Idempotency keys, duplicate-effect protection, end-to-end deadline, bounded retry budget, out-of-order delivery, graceful shutdown |

## Primary References

- [Bass, Clements, Kazman: Software Architecture in Practice (Quality Attribute Scenarios)](https://www.sei.cmu.edu/our-work/publications/)
- [Jon Bentley: Writing Efficient Programs (1982)](https://dl.acm.org/doi/book/10.5555/578130)
- [Brendan Gregg: Systems Performance & USE Method](https://www.brendangregg.com/usemethod.html)
