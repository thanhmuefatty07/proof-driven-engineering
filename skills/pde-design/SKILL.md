---
name: pde-design
description: Use when deciding system architecture, module boundaries, API or data contracts, or technical trade-offs before coding, or when clarifying ambiguous or contradictory engineering specifications. Do not use for writing production code, benchmarking runtime speed, or running live migrations.
license: MIT
metadata:
  version: "1.0.0"
---

# PDE / Architecture & Specification Design

Make consequential architectural, boundary, and contract decisions explicit and falsifiable before writing code. Design defaults strictly to `authority_ceiling: read`: producing a design or migration blueprint NEVER authorizes modifying source code, executing live DDL, or deploying infrastructure.

## Decision Tree

```text
Request asks for architecture, boundary, API/data contract, or spec resolution?
├── Contradictory requirements or mutually exclusive invariants detected?
│   └── STOP: surface exact contradiction + concrete options; block mutating work until resolved.
├── Existing codebase/stdlib/dependency can satisfy all hard requirements?
│   └── Apply Reuse-Before-Build Gate -> prefer extending the existing owner over new abstractions.
├── Consequential architectural trade-off remains?
│   └── Define Quality-Attribute Scenarios -> Compare >= 2 Competing Options under identical constraints
│       -> Declare Explicit Falsifiers & Rejection Criteria (see references/architecture-tradeoffs.md)
└── Spec is unambiguous, falsifiable, and within authority ceiling?
    └── Emit Spec-Before-Code Contract; mark downstream execution/migration waves pending authorization.
```

## 1. Design-Tree Clarification & Contradiction Audit

Before proposing any structure, audit the specification for hidden impossibilities or silent ambiguity:
- **Separate product outcomes from implementation hints:** Distinguish non-negotiable constraints, SLAs, compatibility guarantees, and exclusions from examples or tentative mechanisms.
- **Detect contradictions immediately:** Check for mutually exclusive requirements (for example, $O(1)$ space with unbounded exact history, zero-latency offline writes with global linearizable uniqueness, or strict zero-downtime with a blocking table rewrite). Never silently pick one side and hope nobody notices.
- **Resolve cheaply or escalate sharply:** Resolve unknowns that can be answered by reading local code, configs, or schemas. Ask the user ONLY decision-changing questions, presenting 2–3 concrete options with explicit trade-offs and a clear recommendation.
- **Block dependent mutation:** If a contradiction or missing decision changes the public contract or data layout, mark dependent implementation waves `blocked` while delivering everything independent that is safe to decide.

## 2. Reuse-Before-Build Design Gate

Every new module, service, queue, cache, abstraction layer, or dependency creates permanent maintenance, failure, and testing surface. Test candidates in strict order and adopt the earliest option that meets every hard requirement:

1. **Non-existence:** Does this capability or configurability need to exist at all? Drop speculative extension points, flags, and "future-proofing" nobody requested, and list omitted non-goals explicitly.
2. **Existing codebase owner:** Can an existing module, service, or internal primitive satisfy the requirement without breaking its cohesion?
3. **Standard library or platform native:** Does the language runtime or OS already provide the capability safely?
4. **Already-installed dependency:** Can a verified project dependency handle it without adding a new package?
5. **Smallest new boundary:** Introduce a new component, layer, or dependency ONLY when rungs 1–4 fail a demonstrated requirement, failure-isolation boundary, or measured bottleneck—and document the new failure modes, operational cost, and rollback path it introduces.

**Non-negotiable preservation floor:** Simplicity NEVER justifies cutting trust-boundary validation, tenant/authorization isolation, data-loss/durability safeguards, accessibility, or explicit user requirements.

## 3. Competing Options Under Identical Constraints

For every consequential architectural choice, build a compact trade-off matrix comparing at least two credible options (always including the simplest sufficient or unchanged baseline when viable) under identical quality-attribute scenarios (stimulus, workload, failure mode, budget/invariant). Consult [architecture-tradeoffs.md](references/architecture-tradeoffs.md) for project mapping, design-time cost reasoning, and specialized mechanism obligations (caches, concurrency, lock-free structures, pools, native/SIMD, I/O, indexes, async retries).

| Dimension | Option A (Simplest / Baseline) | Option B (Recommended) | Option C (Rival) |
| --- | --- | --- | --- |
| Satisfies hard constraints & invariants | Yes / No (cite gap) | Yes | Yes |
| Failure, rollback & migration cost | Concrete impact | Concrete impact | Concrete impact |
| Caller, API & data compatibility | Impacted consumers | Impacted consumers | Impacted consumers |
| Expected resource / complexity cost | Hypothesis (not measured) | Hypothesis (not measured) | Hypothesis (not measured) |

Treat design-time performance or scaling estimates strictly as **hypotheses**, never as measured proof (route empirical speed validation to `pde-optimize` or `pde-systems`).

## 4. Explicit Falsifiers & Rejection Criteria

Before finalizing a recommendation, record the exact observable evidence that would **reject** the chosen design:
- Name at least one concrete falsifier (for example: *"Reject Option B if warm-cache authorization readback adds > 2 ms p99 or allows cross-tenant key collision under concurrent revocation"*).
- Name the cheapest discriminating check or prototype that can test the riskiest assumption early.
- Record every mechanism-specific obligation triggered by the design (for example, caching triggers authorization-on-hit, tenant scoping, invalidation, revocation, and bounded eviction).

## 5. Spec-Before-Code Deliverable & Authority Discipline

Produce a crisp, implementation-ready specification that downstream `pde-plan`, `pde-implement`, or `pde-migrate` can execute without inventing behavior:
- **Public contract:** Exact types, inputs, outputs, error states, invariants, idempotency, and backwards-compatibility rules.
- **Data ownership & boundaries:** Single source of truth, affected callers/consumers, trust boundaries, and failure/cleanup semantics.
- **Execution boundary:** On a design-only request, keep `authority_ceiling: read` explicit and mark all code edits, live DDL (`ALTER TABLE`), backfills, and cutovers as `blocked` pending explicit execution approval—never as `ready`.
- Record durable architectural decisions in the project's existing authoritative location; do not scatter one-off ADR files for routine changes.

## Red Flags - Stop and Correct Discipline Failures

| Rationalization | Reality |
| --- | --- |
| "I'll start editing code first to explore the design." | Exploratory edits violate `authority_ceiling: read` and anchor you to sunk-cost code. Finish the spec first. |
| "Let's add a plugin interface and config toggles in case requirements grow." | Speculative abstractions add failure modes and test surface with zero current value. Apply the Reuse-Before-Build Gate. |
| "The two requirements conflict slightly; I'll pick the easier one and proceed." | Silent assumption resolution hides contract defects. Surface the contradiction and block dependent mutation. |
| "Everyone uses pattern X here, so comparing a rival is redundant." | Pattern names do not prove fit. Compare against the simplest baseline under identical scenarios and name a falsifier. |
| "Since I designed the migration plan, I'll mark the DDL and cutover steps `ready`." | Design authorization never grants execution authority (`operate`/`edit`). Mark execution phases `blocked` pending approval. |
| "This architectural estimate shows it will be 5x faster." | Cost reasoning is a hypothesis, not a measurement. Label it `INFERRED` and gate speed claims on `pde-optimize`. |

## Exit Oracle & `NOT VERIFIED` Ledger

Design is complete only when all five artifacts are present:
1. Unambiguous specification of contracts, data ownership, invariants, and non-goals (or explicit blocking questions on unresolved contradictions).
2. Reuse-Before-Build justification showing why simpler baselines were kept or rejected.
3. Competing options comparison evaluated under identical quality-attribute scenarios.
4. Explicit falsifier(s) and mechanism obligations (security, durability, compatibility, rollback).
5. Clear epistemic labels separating **`SOURCE-BACKED`** local code/contract facts, **`INFERRED`** cost/scaling hypotheses, and **`NOT VERIFIED - <assumption and gate>`** (such as unmeasured runtime throughput, production workload distribution, or live migration rehearsal).
