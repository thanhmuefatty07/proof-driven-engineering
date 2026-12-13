# Test Quality, Sensitivity, and Artifact Lifecycle

Use this reference when designing, adding, selecting, running, or interpreting tests. The objective is evidence that rejects plausible defects in the requested behavior. More tests, files, coverage, or repetitions are not acceptance criteria. Preserve mandatory repository gates and all required behavioral boundaries.

## Diagnose Before Expanding Tests

When a check fails, inspect the first meaningful failure, actual inputs, owning path, and violated invariant before adding cases. Apply the formal infection chain discipline (Zeller, *Why Programs Fail*): `Defect (Code) -> Infection (State) -> Failure (Observable)`. Patching an observable failure with a local guard or null-check without tracing the infection back to the causal defect leaves corrupted state circulating downstream. Route unknown failures to `pde-diagnose` to isolate the causal owner and inspect sibling paths. Add a test only for a demonstrated coverage gap, not to compensate for an unexplained cause. If another run or case adds no new discriminating evidence, apply the progress gate in `pde-plan` instead of multiplying files or inputs.

## Define a Discriminating Check

For each material requirement, map:

`requirement -> plausible defect -> nearest existing check + exact gap -> independent expected result -> exercised boundary -> decisive assertion -> run/artifact cost -> verification limit`

Derive expectations from the contract, trusted examples, protocol, or an independent reference. Do not copy candidate implementation code into the oracle, generate expected output with the code under test, or approve snapshots without inspecting their semantics. Assert returned values, persisted state, externally visible effects, and required absence of effects where relevant. A success flag, mock call count, file existence, or source-text match alone is insufficient for a behavioral claim; structural checks remain valid strictly for structural rules.

Build this compact map in private task notes before editing tests; do not create a separate plan or evidence file per case by default. Name the closest existing check and the exact behavior or boundary it fails to prove. Reject a proposed case when an existing check already catches the same plausible defect at the required boundary, or when its only distinction is an internal branch, mock call, or arbitrary input without a distinct contract partition. Reuse or extend the owning suite and fixtures; a new test file requires a distinct owner, boundary, runner, fixture lifecycle, or CI-selection need.

Keep one scenario and one clear failure signal per test. A real end-to-end journey or state transition may execute multiple calls within one scenario; split checks when one failure would mask another or when they exercise different owners, boundaries, setup/lifecycle rules, or recovery paths. Parameterize only contract partitions sharing the same invariant and oracle. Do not create separate files for equivalent examples, multiply arbitrary inputs, or generate Cartesian products without a contract or failure model demanding them. Do not add tests for reversible prose or mechanical edits merely to raise counts.

Establish an independent oracle before implementation. For a defect, observe the intended behavioral failure (Red) against the known bad behavior before implementing the fix (Green). Import, collection, syntax, environment, or unrelated failures do not prove regression-test sensitivity. When practical, challenge an important oracle with a controlled wrong result or minimal mutation in an isolated copy. Never rewind dirty user work, weaken a live system, or leave a mutated implementation behind. If safe sensitivity confirmation is impossible, disclose the missing sensitivity evidence honestly rather than inventing a Red/Green narrative.

## Keep the Test Portfolio Focused

Before adding or removing tests, map relevant existing checks to their contract, plausible defect, independent oracle, exercised boundary, and decisive assertion. Add the smallest set covering each distinct defect class and required interaction. Set the stop condition before editing: every required defect class either already has a check at the required boundary or receives one minimal sensitive case. Stop once those obligations are met. If a critical boundary cannot be exercised safely or locally, record it as `NOT VERIFIED`; speculative extra unit tests cannot close that gap.

Names, source similarity, shared fixture values, and line-coverage overlap do not establish behavioral redundancy. Consolidate or remove a test only after confirming that the surviving check preserves the exact contract, oracle, boundary, and failure signal; that the removed test contributes no independent assertion or failure mode; and that no discovery rule, CI job, manifest, or document depends on it. Verify where practical that the surviving check rejects a representative defect. Preserve a test whenever it guards a distinct behavior or boundary, and retain uncertain cases for review rather than deleting speculatively. Never set arbitrary test-count targets or drop valid boundary, failure, or recovery cases just to shrink runtime.

## Targeted AST-Delta Mutation Sensitivity

Mutation testing is an optional targeted diagnostic—not a mandatory ritual or standalone quality metric. A mutation score alone is never an acceptance criterion; single-operator edits cannot model omitted state transitions, missing authorization rules, or recovery failures. Focus mutations strictly on changed code and immediate semantic boundaries (empty inputs, state invalidation, ordering, cancellation, authorization denials, concurrent access). Avoid broad suite-wide mutation campaigns that inform no concrete decision. Retain distinct tests even when they reject the same mutant for different reasons.

Count a mutant as detected ONLY when the intended behavioral assertion fails. Compilation, import, collection, setup, or unrelated failures reveal a broken mutation run, not an effective oracle. Audit every surviving mutant before editing tests: it may uncover a real missing contract case, or it may be equivalent, redundant, externally unobservable, or require brittle implementation-coupled assertions. Never add implementation-coupled assertions merely to boost a mutation score; record equivalent or unobservable survivors honestly as limits.

## Match Realism to the Claim

Use the smallest real execution path sufficient to expose the defect. Synthetic data can exercise real code and real local boundaries without touching private data.

| Claim | Relevant Evidence | Limit to Preserve |
| --- | --- | --- |
| Domain behavior | Real function, contract-derived edge and invalid cases | Does not establish integration |
| Persistence or file handling | Real driver/filesystem, reload or fresh process, required failure/atomicity cases | In-memory substitutes do not prove durability or OS semantics |
| API or event compatibility | Real serializer and producer/consumer contract, malformed and denied cases | Mocked responses do not prove remote provider behavior |
| User journey or native platform | Running application on the claimed platform and critical path | Browser preview does not prove native behavior; one OS does not prove another |
| Security or recovery | Concrete denied operation, failure/restart scenario, and protected-state assertion | Happy path or silent static scan is insufficient |
| Performance | Comparable workload, consumed outputs, repeated measurements, and units | A single timing assertion or fast run is not a general speed claim |

Use test doubles strictly for controlled dependency failures, deterministic clocks/seeds, or unavailable external boundaries. Keep the system under test real, verify the real boundary separately when required, and label the unexercised layer `NOT VERIFIED`. Never contact production or trigger external side effects solely to make a test realistic.

Select only relevant boundary classes: empty/min/max inputs, malformed data, denied access, duplicate/reordered/concurrent operations, stale state, interruption, timeout, and dependency failure. Use bounded property/fuzz runs where input spaces warrant them, retaining the seed and minimal failing counterexample.

## Execute and Report Honestly

Run a focused decisive check first, then mandatory repository gates and the affected contract closure. Broaden for changed shared boundaries, discovered failures, or unresolved risk. Do not rerun an entire suite after every tiny edit or re-execute unchanged tests until a flake turns green.

Resolve the supported runtime from project manifests, lockfiles, toolchain pins, and CI before running tests. Invoke the repository's locked runner and verify the actual executing binary version; a bare executable on `PATH` can silently pick an incompatible runtime. Label deliberate multi-version compatibility matrices separately. Collection or syntax failures under an unsupported runtime are environment findings, not product regressions or valid Red tests.

For consequential checks, retain exact command, working directory, input revision/hashes, runtime/platform, selected scope, host-observed exit code, executed/skipped/error counts, and decisive output. Observe completion; launching a job is not a pass. Zero executed tests, all-skipped targets, timeouts, or shell pipelines masking runner exit codes cannot satisfy a behavioral gate.

Treat runner output strictly as a claim from the process that produced it. Host-captured exit codes and stdout reflect what the host observed; JUnit/JSON reports reflect what the runner wrote. Hashes confirm post-capture byte integrity, not that intended tests ran or asserted intended behavior. Workspace-controlled pytest plugins, `conftest.py`, wrappers, or tests can alter collection or fabricate reports. For ordinary checks, inspect the command, selected test IDs, counts, decisive assertions, and host exit status, and disclose workspace/runner trust when material. Claiming resistance to workspace tampering requires an independently controlled OS-isolated observer; without it, mark authenticity `NOT VERIFIED`.

Separate unit, integration, end-to-end, static, and manual evidence. Never report unrun checks, stale output, synthetic receipts, self-review, or mock-only tests as live execution. Keep unavailable local checks explicitly marked `NOT VERIFIED - <reason>`. Never delete assertions, broaden exception catches, silence warnings, rewrite expectations, or disable gates to achieve green output.

## Own Temporary Data Before Creating It

Before executing a test that writes files, declare its owner, scratch root, expected byte/file growth, time/workload bounds, available disk capacity, and cleanup disposition. Check free space on source and archive volumes for material writes, honor runner limits, and avoid unbounded workloads when hard limits are absent.

Isolate mutable fixture state per test or worker; share immutable expensive setup only when isolation holds. Reuse compatible build caches keyed by toolchain, target, flags, features, and dependencies instead of cloning checkouts or target directories per retry. Never copy private data or full caches into synthetic fixtures.

Use host-approved temporary roots with scoped lifetimes (context managers, fixture finalizers, RAII). Close processes, file handles, database connections, and memory mappings before removing directories. Verify cleanup on both success and representative assertion/setup failure paths when authoring lifecycle helpers. Normal teardown is not crash recovery: identify interrupted runs and clean only confirmed abandoned, owned paths via repository recovery procedures.

On failure, retain only the smallest sufficient sanitized diagnostic or reproducer; never retain whole successful scratch runs by default or recursively delete another run's directory. Resolve and verify deletion targets, reject symlink/junction escapes outside the authorized root, and inspect runner retention rules (for example, pytest `--basetemp` wipes its chosen directory without pruning older unique roots—never point it at a shared cache, repo, or active run).

## Primary References

- [Google Testing Blog: Mutation Testing](https://testing.googleblog.com/2021/04/mutation-testing.html)
- [Google Testing Blog: Increase Test Fidelity By Avoiding Mocks](https://testing.googleblog.com/2024/02/increase-test-fidelity-by-avoiding-mocks.html)
- [Google Testing Blog: Keep Tests Focused](https://testing.googleblog.com/2018/06/testing-on-toilet-keep-tests-focused.html)
- [pytest Temporary Directory Ownership and Retention](https://docs.pytest.org/en/stable/how-to/tmp_path.html)
- [pytest Fixture Teardown and Safe Cleanup](https://docs.pytest.org/en/stable/how-to/fixtures.html#teardown-cleanup-aka-fixture-finalization)
- [Empirical Mutation Testing (Just et al., FSE 2014)](https://homes.cs.washington.edu/~mernst/pubs/mutation-testing-fse2014.pdf)
- [Google Mutation Testing (Petrovic & Ivankovic, ICSE 2018)](https://testing.googleblog.com/2021/04/mutation-testing.html)
- [Industrial TDD Defect Study (Nagappan et al., EMSE 2008)](https://www.microsoft.com/en-us/research/publication/realizing-quality-improvement-through-test-driven-development-results-and-experiences-of-four-industrial-teams/)
- [Why Programs Fail: Systematic Debugging (Zeller, 2009)](https://www.whyprogramsfail.com/)
