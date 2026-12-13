---
name: pde-test
description: Use when designing, writing, running, auditing, or consolidating automated tests, regression reproducers, or test-sensitivity checks for code behavior. Do not use for debugging unknown failures, browser visual checks, performance benchmarking, or final multi-requirement sign-off.
license: MIT
metadata:
  version: "1.0.0"
---

# PDE / Discriminating Test Engineering & Sensitivity

Produce the smallest set of high-fidelity tests that decisively rejects plausible defects at the claimed boundary. Test count, file count, or raw line-coverage percentage are never acceptance criteria. If a test fails for an unknown reason, trace the defect with `pde-diagnose` before writing additional tests; for browser/layout journeys route to `pde-ui`; for end-to-end completion sign-off route to `pde-verify`.

## Decision Tree

```text
Designing, writing, running, auditing, or consolidating tests?
├── Resolving runtime? -> Pin exact project runtime from manifests/lockfiles/CI FIRST (never bare PATH).
├── Adding or editing tests?
│   └── Build Minimal Discriminating Case Map -> verify nearest existing check + exact gap
│       -> Derive Independent Acceptance Oracle -> verify Real-Boundary Fidelity over mocks
│       -> Observe intended Red failure before fix (or targeted AST-delta mutation on changed code).
├── Running or auditing test suites?
│   └── Inspect command, selected test IDs, executed/skipped/error counts, and runner trust limits
│       (0 executed or all-skipped = FAIL).
└── Writing temporary test data or fixtures?
    └── Declare scratch owner, bounds, and RAII/finalizer teardown BEFORE creating files
        (see references/testing-quality.md).
```

## 1. Test-First Independent Acceptance Oracles

Derive every expected output strictly from the specification, protocol, domain invariant, or an independent reference implementation:
- **Never copy implementation logic into the oracle**, generate golden values from the candidate code being tested, or auto-approve snapshots without inspecting semantics.
- **Assert externally observable behavior:** returned values, persisted state, externally visible effects, and required *absence* of side effects. A bare boolean flag, mock call count, file existence check, or source-text regex cannot substantiate a behavioral contract.
- **Observe a true Red failure first:** For bugfixes and new contract clauses, observe the test fail for the exact intended behavioral mismatch before implementing the fix. An `ImportError`, syntax error, collection failure, or missing fixture proves a broken harness—not a sensitive regression test.

## 2. Minimal Discriminating Test Case Map

Before creating or modifying test files, map each material requirement concisely in private working notes:

`requirement -> plausible defect -> nearest existing check + exact gap -> independent oracle -> exercised boundary -> decisive assertion -> run/artifact cost -> verification limit`

- **Extend the owning suite by default:** Reject a proposed test if an existing check already catches the same defect class at the same boundary. Open a new test file only for a distinct owner, runner setup, boundary, or fixture lifecycle.
- **One clear failure signal per test:** Parameterize only contract partitions sharing the same invariant and oracle; reject Cartesian-product test bloat and redundant prose-edit tests.
- **Consolidate safely or keep:** Line-coverage overlap does not prove behavioral equivalence. Remove or merge a test ONLY after proving the surviving test preserves the exact contract, boundary, failure signal, and CI discovery hooks—and never delete valid boundary, failure, or recovery cases merely to speed up CI.

## 3. Real-Boundary Fidelity Over Mocks

Exercise the smallest real execution path that can actually expose the defect:
- **Prefer real local components:** Real parsers, serializers, filesystem, SQLite/database drivers (with fresh-connection reload), and real CLI subprocesses beat permissive mocks that accept invented method signatures.
- **Scope doubles tightly:** Use fakes or stubs only for controlled dependency faults, deterministic clocks/seeds, or unavailable external services—keep the unit under test real and label the unexercised external boundary `NOT VERIFIED`.
- **Never touch production** merely to increase test realism; `authority_ceiling` governs all external side effects.

## 4. Project-Pinned Runtime Verification & Runner Trust Limits

- **Pin the runtime explicitly:** Resolve the supported runtime version from `pyproject.toml`, lockfiles, `.tool-versions`, or CI configs, invoke the repository's locked runner, and verify the actual executing binary version (`python --version`, `node -v`, `rustc --version`). A collection or syntax error under an unpinned `PATH` binary is environment evidence, never a product defect.
- **Respect runner evidence trust limits:** Treat runner stdout, exit codes, JUnit/JSON reports, and file hashes as claims from the workspace process. Project-controlled `conftest.py`, pytest plugins, wrappers, or monkeypatched tests can suppress collection or fabricate green reports.
  - Always inspect the exact command, selected test IDs, executed/skipped/error counts, decisive assertions, and host-observed exit status.
  - **Zero executed tests, an all-skipped target, a timeout, or a shell pipeline masking exit status CANNOT satisfy a behavioral gate.**
  - Claiming tamper resistance requires an OS-isolated observer outside workspace write control; otherwise declare workspace-runner trust explicitly or mark tamper resistance `NOT VERIFIED`.

## 5. Targeted AST-Delta Mutation Sensitivity

Apply targeted mutation sensitivity (Just et al., FSE 2014; Petrovic & Ivankovic, ICSE 2018) as an optional, high-leverage diagnostic on **changed code and immediate contract boundaries** (empty inputs, state invalidation, off-by-one limits, authorization denials, concurrency ordering)—never as a vanity suite-wide mutation-score chase:
- Count a mutant as killed ONLY when the **intended behavioral assertion** fails (compilation, import, collection, or setup crashes indicate an invalid mutant run, not oracle sensitivity).
- Review every surviving mutant before touching tests: if it exposes a real missing contract partition, add one minimal sensitive case; if it is equivalent or purely internal, do NOT write brittle implementation-coupled assertions just to inflate a score.

## 6. Bounded Temp-Dir & Teardown Lifecycle

Before running any test that writes temporary artifacts, declare its scratch owner, expected size/time bounds, and cleanup mechanism (full details in [testing-quality.md](references/testing-quality.md)):
- Isolate mutable fixture state per test/worker; use RAII, context managers, or fixture finalizers; close files, subprocesses, and database connections before directory removal.
- Verify cleanup on both success and representative assertion/setup failure paths; never copy caches or private data into synthetic fixtures.
- Audit tool retention behavior (for example, pytest `--basetemp` clears its target directory without pruning older unique roots—never point it at a shared cache, repo, or active run) and reject symlink/junction escapes outside authorized scratch roots.

## Red Flags - Stop and Correct Discipline Failures

| Rationalization | Reality |
| --- | --- |
| "Line coverage is 96%, so the behavior is thoroughly verified." | Coverage measures execution, not assertion strength. Verify with an independent oracle or targeted AST-delta mutant. |
| "Mocking the database and serializer keeps the test fast and clean." | Mocks hide schema, transaction, serialization, and contract breaks. Use the smallest real local boundary. |
| "The test failed with `ModuleNotFoundError` before my fix, proving Red->Green." | Import/syntax/collection errors prove a broken environment, not behavioral sensitivity. Fix harness first. |
| "Pytest exited 0 with 0 failures [with 0 collected or 12 skipped]." | Zero executed or all-skipped tests provide zero behavioral evidence and fail the gate. |
| "I'll adjust the expected value in the test so the suite turns green." | Rewriting expectations to match candidate output destroys the oracle. Reconcile against the independent contract. |
| "I'll assert private helper call order to kill this surviving mutant." | Brittle implementation-coupled assertions punish refactoring without guarding observable contracts. |
| "Bare `python` on `PATH` is fine for a quick test run." | Unpinned `PATH` binaries silently mask version-specific regressions. Use the project-pinned runtime. |

## Exit Oracle & `NOT VERIFIED` Ledger

Testing work is complete only when:
1. Every material requirement maps to a sensitive, independently derived check at its claimed boundary (with pinned runtime version, exact command, selected test IDs, executed/skipped/error counts, and host exit code recorded).
2. Any targeted mutation sensitivity check confirmed behavioral failure (not setup/import crashes) and left the repository clean of temporary mutations or scratch leaks.
3. Unit, integration, static, and manual evidence are reported separately, and every unexercised boundary (mocked external service, untested OS/architecture, unverified tamper resistance) is recorded explicitly as **`NOT VERIFIED - <boundary and reason>`**.
