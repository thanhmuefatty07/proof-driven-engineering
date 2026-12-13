---
name: pde-research
description: Use when verifying technical facts, comparing tools, libraries, or standards, checking version cutoffs and upstream behavior, or grounding unfamiliar or version-sensitive dependencies and APIs. Do not use for writing production code, debugging runtime failures, or executing migrations.
license: MIT
metadata:
  version: "1.0.0"
---

# PDE / Research & Dependency Grounding

Establish primary-source technical truth that changes an engineering decision. Read-only (`authority_ceiling: read`) is the default; bounded read-only reflection or local probes never authorize editing project files, upgrading lockfiles, or installing speculative packages.

## Decision Tree

```text
Request requires external facts, comparisons, version cutoffs, or unfamiliar APIs?
├── Unfamiliar / version-sensitive package, flag, config key, or stdlib symbol?
│   └── Run 3-Stage Dependency Grounding (see references/dependency-grounding.md)
│       ├── Missing import? -> Inspect active env & lockfile FIRST; NEVER pip/npm install a guessed name.
│       └── New dependency candidate? -> Verify upstream identity, license, and metadata without executing it.
├── Comparing technologies, standards, or engineering claims?
│   └── Lock decision criteria, target versions, cutoff date, and falsifier BEFORE searching.
│       └── Open primary sources -> Run Rival-Explanation & Counterevidence Audit -> Fill Claim Ledger.
└── Remaining searches cannot alter the decision and required coverage is met?
    └── STOP searching; emit traceable evidence, caveats, and NOT VERIFIED boundaries.
```

## 1. Frame the Decision and Cutoff Before Searching

Define six fields before running queries or reading docs:
1. **Decision & audience:** What concrete choice depends on this research, and what level of technical rigor does the consumer need?
2. **Version & platform pins:** Exact language runtime, framework, OS, CPU architecture, or protocol version actually running in the target environment. Never silently extrapolate from a newer release's documentation.
3. **Cutoff date & volatility:** For moving specs, security advisories, pricing, or release timelines, record the reference date and check for superseding releases or errata.
4. **Comparison criteria & hard constraints:** Identical eligibility, workload, setup costs, operational overhead, and non-negotiable constraints across all candidates—always including unchanged current behavior when viable.
5. **User assertions vs unverified claims:** Separate facts supplied by the user from hypotheses requiring verification.
6. **Pre-declared falsifier:** Write down what observation would overturn your preferred hypothesis *before* collecting supporting citations.

## 2. Primary-Source Hierarchy & Echo-Chamber Check

Use web search strictly for discovery; open and verify the underlying primary source before relying on a claim.

| Priority | Source Class | What It Establishes |
| --- | --- | --- |
| 1 | Resolved local artifact, lockfile, or bounded local reproduction | What actually runs in this workspace |
| 2 | Version-matched official source code, RFC/spec, release notes, or `.pyi`/header definitions | Exact exported API surface and documented contract |
| 3 | Peer-reviewed benchmarks or empirical studies (inspecting methodology, sample size, baseline, limits) | Measured behavior under stated conditions |
| 4 | Vendor claims, blog posts, forum answers, or search snippets | Leads to verify—never standalone proof that an integration works here |

Check whether multiple citing articles merely echo one original post or press release. Three copies of the same claim count as one weak source, not independent corroboration.

## 3. Rival-Explanation & Counterevidence Audit

For every consequential recommendation, actively search for failure reports, breaking changes, deprecation notices, performance cliffs, and a credible rival explanation:
- Compare all candidates on equal terms (same workload, cold/warm state, setup cost, and constraints).
- Avoid artificial "both-sides" balance when one option directly contradicts primary evidence or measured observation.
- Record unresolved upstream disagreements explicitly instead of smoothing them over.
- Maintain a compact **Counterevidence Ledger** for every material claim:

| Claim | Primary source or observation | Version & applicability | Counterexample or gap | Decision |
| --- | --- | --- | --- | --- |
| Setting X applies in prod | Versioned docs + local config readback | Build 2.4, Linux x86_64 | Org policy file may override local key | Verify effective runtime value |

## 4. Three-Stage Dependency & API Grounding (Slopsquatting Ban)

Apply full three-stage grounding from [dependency-grounding.md](references/dependency-grounding.md) before recommending or adopting any unfamiliar library, CLI flag, config schema, or version-sensitive standard-library symbol:
- **Stage 1 — Identity & Version:** Resolve exact distribution name, import namespace (distinct under PEP 508/517/621, e.g. `PyYAML` -> `yaml`, `beautifulsoup4` -> `bs4`), upstream owner, lockfile version, and artifact source. Never assume an import name is a valid package name; guard against typosquatting, dependency confusion, and attacker-registered hallucinated package names (slopsquatting).
- **Stage 2 — Surface Inspection:** Verify exact exported symbols, signatures, and return shapes via safe reflection (`inspect.signature`, `dir`), type stubs, or version-matched upstream source. Never guess parameter names or optional flags from memory.
- **Stage 3 — Target Probe:** Where safe and authorized, run a bounded probe (including negative/boundary cases) against the real target runtime; an import succeeding or a permissive mock passing never proves runtime semantics.

**Hard security boundaries:**
- Never install a guessed dependency to silence an `ImportError` / `ModuleNotFoundError`.
- Never probe an unknown third-party package by installing or importing it on the host; inspect metadata and source without execution first.
- Never leak credentials, internal hostnames, or private package names into public web queries.

## 5. Transfer & Licensing Gate

When adapting an external pattern, algorithm, or architecture into a project, document:
1. The exact underlying mechanism (not just the brand name),
2. Why it fits the project's constraints,
3. What is deliberately omitted to avoid bloat,
4. What evidence would falsify the adaptation, and
5. License compatibility before copying any code or prose.

## Red Flags - Stop and Correct Discipline Failures

| Rationalization | Reality |
| --- | --- |
| "I remember this library's signature from training; no need to check the installed version." | APIs shift across minor versions (`itertools.batched` in Py 3.12 vs 3.11). Run Stage 2 reflection or inspect version-matched docs. |
| "Import `foo` failed, so I will `pip install foo` to test quickly." | Distribution names diverge from import names and slopsquatting targets missing imports. Inspect lockfile and env first. |
| "Three blog posts confirm this flag exists and fixes the issue." | Blogs frequently repeat one outdated post. Open the version-matched spec, source, or `--help` output. |
| "Vendor documentation states it works, so integration is verified." | Vendor docs prove only what was promised; local config, policy overrides, or runtime versions can still break it. |
| "I already have enough evidence to support my preference; counterevidence would slow us down." | Skipping counterevidence turns research into confirmation bias. Record the strongest failure mode or rival first. |
| "Let me edit the lockfile or code while I am reading the docs." | Research defaults to `read`. Respect `authority_ceiling` and hand off edits to `pde-implement` only when authorized. |

## Exit Oracle & `NOT VERIFIED` Ledger

Research is complete only when every material claim maps to a traceable primary location (local path/hash or versioned URL), its version cutoff, and an explicit epistemic label:
- **`VERIFIED within scope`:** Confirmed by bounded local reflection or reproduction against the target runtime.
- **`SOURCE-BACKED`:** Grounded in version-matched official spec, source, or primary empirical study (citing version and date).
- **`INFERRED`:** Logical synthesis across primary sources, with explicit residual uncertainty.
- **`NOT VERIFIED - <gap and reason>`:** Any unprobed runtime behavior, offline/inaccessible upstream source, unresolved vendor conflict, or unverified license/security audit.
