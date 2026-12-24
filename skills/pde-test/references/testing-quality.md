# Test Quality, Sensitivity, and Artifact Lifecycle

## Diagnose Before Expanding Tests
Signals: diagnose, infection chain, Zeller, causal owner, failing test
Path signals: tests/*, test_*.py, *_test.go

Inspect the first real failure, inputs, owner, and broken invariant before adding tests. Follow `Defect -> Infection -> Failure`; route unknown faults to `pde-diagnose` and check siblings. Add tests only for proven gaps.

## Define a Discriminating Check
Signals: oracle, spec, red-first, boundary, guard disjunct, type is not int, sensitivity
Path signals: tests/*, conftest.py

Map silently: `requirement -> defect -> existing gap -> independent oracle -> real boundary -> assertion -> cost -> limit`. Derive expectations from specs/contracts—never copy candidate code or blindly approve snapshots. Assert observable values, persisted state, and absence of forbidden effects (not bare booleans, mock counts, or source regexes).

Keep one signal per test without Cartesian bloat. Test every boundary (`below`/`at`/`above`) and every branch of multi-clause guard disjuncts (`if a or b:` needs separate `a`-only and `b`-only failures); in Python guard integers with `type(x) is not int` (rejecting `bool`). For bugfixes/repros, observe true behavioral Red before Green (import/syntax/collection errors are broken harnesses, never valid Red). Disclose missing sensitivity proof.

## Keep the Test Portfolio Focused
Signals: test portfolio, consolidation, redundant tests, stop condition
Path signals: tests/*

Add the smallest set covering each distinct defect class and stop once met; mark unexercisable boundaries `NOT VERIFIED`. Merge/delete a test ONLY after proving preserved contract, oracle, boundary, failure signal, and CI discovery—retain uncertain boundary/recovery tests.

## Targeted AST-Delta Mutation Sensitivity
Signals: mutation testing, AST mutant, surviving mutant, equivalent mutant
Path signals: tests/*, src/*

Target mutations strictly on changed code and immediate semantic boundaries (empty, invalidation, order, cancel, authz denials, concurrency)—never suite-wide campaigns or score quotas. Count kills ONLY on behavioral assertions; audit survivors before editing and never add brittle private-internal assertions for equivalent mutants.

## Match Realism to the Claim
Signals: realism, mocks, test doubles, persistence, concurrency, property fuzz
Path signals: tests/*, fixtures/*

| Claim | Relevant Evidence | Limit to Preserve |
| --- | --- | --- |
| Domain | Real function, contract edges & invalid inputs | Does not prove integration |
| Persistence / FS | Real driver/FS, reload/fresh process, atomicity | In-memory omits OS durability |
| API / events | Real serializer, malformed & denied cases | Mocks != remote provider |
| UI / native | Running app on claimed platform/path | Preview != native; 1 OS != all |
| Security / recovery | Denied op, crash/restart, protected state | Happy path/silent scan insufficient |
| Performance | Comparable load, consumed output, repeated runs | Single run != general speedup |

Use doubles only for fault injection, fixed clocks/seeds, or unavailable externals (`NOT VERIFIED`). Save failing property/fuzz seeds.

## Execute and Report Honestly
Signals: pinned runtime, runner trust, exit code, skipped tests, conftest, tamper resistance
Path signals: pyproject.toml, .github/workflows/*, pytest.ini, conftest.py

Resolve pinned runtimes from manifests/lockfiles/CI (never bare `PATH`). Retain exact command, cwd, input hashes, runtime version, selected IDs, host exit, and ran/skipped/error counts. Zero ran, all-skipped, timeout, or masked exits fail. Disclose workspace-runner trust (`conftest.py`/plugins can alter reports; tamper resistance needs an OS-isolated observer, else `NOT VERIFIED`). Separate unit, integration, E2E, static, and manual evidence.

## Own Temporary Data Before Creating It
Signals: temp directory, teardown, basetemp, symlink escape, handle close, cleanup
Path signals: tests/*, conftest.py

Declare temp owner, scratch root, byte/time bounds, and cleanup first. Isolate mutable state per test/worker; use RAII/finalizers, close handles/DBs/processes before removal, verify teardown on pass and fail. Block symlink/junction escapes outside scratch roots and never point `--basetemp` at shared caches, repos, or active runs.

## Primary References
Signals: references, Google Testing, pytest, Just mutation, Nagappan TDD, Zeller

- [Google Testing: Mutation](https://testing.googleblog.com/2021/04/mutation-testing.html) | [Avoiding Mocks](https://testing.googleblog.com/2024/02/increase-test-fidelity-by-avoiding-mocks.html) | [Keep Focused](https://testing.googleblog.com/2018/06/testing-on-toilet-keep-tests-focused.html)
- [pytest tmp_path](https://docs.pytest.org/en/stable/how-to/tmp_path.html) | [Just et al. (FSE 2014)](https://homes.cs.washington.edu/~mernst/pubs/mutation-testing-fse2014.pdf) | [Nagappan TDD](https://www.microsoft.com/en-us/research/publication/realizing-quality-improvement-through-test-driven-development-results-and-experiences-of-four-industrial-teams/) | [Zeller](https://www.whyprogramsfail.com/)
