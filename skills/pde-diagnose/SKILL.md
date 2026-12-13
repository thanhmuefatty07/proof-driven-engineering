---
name: pde-diagnose
description: Use when investigating a bug, crash, test failure, regression, flaky race condition, or unexpected runtime behavior whose root cause is not yet proven. Do not use for building new features, performance tuning of working code, or read-only PR reviews.
license: MIT
metadata:
  version: "1.0.0"
---

# PDE / Systematic Root-Cause Diagnosis

Prove the earliest causal defect before modifying production code. Diagnosis defaults to `authority_ceiling: read` (plus `local-verify` for safe local read-only reproductions): explaining why a build, test, or release failed NEVER authorizes patching source files, altering live systems, or deploying fixes unless implementation is explicitly requested.

## Decision Tree

```text
Bug, crash, regression, test failure, or flaky behavior reported?
├── Phase 1: Capture expected vs observed, pinned runtime/env, and classify failure domain
│   └── Environment / wrong runtime / bad fixture? -> Prove env mismatch; do NOT patch product code.
├── Phase 2: Reproduce at the real consumer -> shrink to minimal delta reproducer
│   └── Cannot reproduce locally? -> Bound claim, log ruled-out causes, stop guessing.
├── Phase 3: Walk Zeller chain (Defect -> Infection -> Failure) + test Rival Hypotheses
│   └── Run cheapest discriminating probe at the separating boundary.
├── Diagnosis-only request (`authority_ceiling <= local-verify`)?
│   └── Keep workspace intact; report causal path, discriminating proof, rivals, next probe.
└── Authorized fix (`authority_ceiling >= edit`)?
    └── Phase 4: Keep failing regression oracle -> fix causal owner -> check sibling callers.
        └── Failed twice OR caused sibling regression? -> LATS 2-STRIKE BACKTRACK immediately.
```

## Phase 1: Capture Evidence & Classify the Failure Domain

Collect the ground truth before touching any file or forming a fix idea:
- **Exact contract delta:** Expected behavior, observed behavior, first failing command/event/stack frame, last known good commit or build, and scope of impacted consumers.
- **Execution environment:** Exact resolved runtime version (`python --version`, `rustc --version`, `node -v`), lockfile state, compiler flags, OS/architecture, and active config overrides.
- **Failure-domain separation:** Distinguish a true product defect from wrong runtime on `PATH` (for example, Python 3.11 vs 3.12 syntax/stdlib mismatch), broken test harness, file permissions, corrupted input data, or unsupported configuration.
- **Preserve volatile evidence:** Capture logs, crash dumps, and failing state before retrying commands that could overwrite them.

## Phase 2: Reproduce at the Real Consumer & Shrink to Minimal Delta

- **Start at the failing entry point:** Reproduce through the real CLI, API, or test consumer with identical runtime, arguments, and preconditions—never trigger repeated live external side effects.
- **Shrink the input (Delta Debugging):** Minimize the failing input, fixture, or call sequence until removing any single remaining element makes the failure vanish.
- **Contrast pass vs fail at first divergence:** Compare a minimal passing run against the minimal failing run to pinpoint the exact earliest state transition where values diverge.
- **Concurrency & intermittent faults:** Record event ordering, clocks, shared state, and input distributions. Reproduce races with deterministic lifecycle barriers, latches, or controlled interleavings (`Loom`, `TSan`, barrier hooks)—never assume a timing `sleep` proves or fixes a race.

## Phase 3: Zeller Infection Chain & Discriminating Rival Hypotheses

Apply Andreas Zeller's formal causal model (*Why Programs Fail*):

```text
Defect (faulty code / missing invariant at owner)
   └──> Infection (corrupted internal state / wrong value propagated)
           └──> Failure (observable crash, wrong return, failed assertion)
```

1. **Walk backwards from Failure to Defect:** Trace every state transition backwards from the observable symptom until you identify the **earliest broken invariant**, the exact code owning that invariant, and every sibling consumer sharing the same corrupted state. Patching at the Failure site while leaving the Infection alive merely hides the bug downstream.
2. **State at least two competing hypotheses:** Pair your leading explanation with at least one credible rival hypothesis that makes a **different observable prediction**.
3. **Run the cheapest discriminating probe:** Inspect one boundary value, toggle one isolated condition, or run a targeted diagnostic that decisively separates the leading hypothesis from the rival. A missing import and a corrupted return value require completely different probes.

## Phase 4: Bounded Diagnosis Report OR Causal Owner Fix

- **Diagnosis-only (`authority_ceiling` = `read` / `local-verify`):** Leave the workspace completely unchanged. Report exact trigger, Defect -> Infection -> Failure chain, discriminating evidence, any uneliminated rival hypotheses, and the next separating probe.
- **Authorized fix (`authority_ceiling >= edit`):**
  1. Lock the minimal failing regression oracle first and confirm it fails for the **exact behavioral reason** (not syntax, import, or collection error).
  2. Repair the **causal defect owner** once—never duct-tape one caller while leaving sibling paths broken.
  3. Re-run through the original failing consumer AND inspect the nearest unaffected sibling case to catch regressions.
  4. Preserve error semantics, trust-boundary validation, and recovery behavior.

## LATS 2-Strike Backtracking & User-Work Preservation

Record every diagnostic/fix attempt explicitly as:

`hypothesis -> discriminating probe -> observation -> decision`

**Hard 2-Strike Rule:** If a repair attempt fails **twice** OR triggers a sibling regression, **STOP** layering speculative patches immediately:
- Reject the current mental model, revisit the invariant owner, and formulate a genuinely distinct rival cause.
- Undo ONLY your own clearly attributable hunks after checking for overlapping edits.
- **NEVER** execute blanket `git checkout`, `git reset`, `git clean`, or `git stash` on a shared working tree. If authorship of a modified file is ambiguous, leave the file untouched and experiment inside an isolated copy or worktree.
- If no authorized probe can add new discriminating evidence, stop cleanly, preserve the minimal reproducer, and report the exact blocker.

## Strict Anti-Symptom-Masking Ban

Never declare a defect resolved by hiding its observable failure:
- No downstream null-checks, default fallbacks, or broad `except Exception` catches that swallow corrupted state.
- No blind retry loops or `sleep()` delays to paper over race conditions or timeouts.
- No disabling validation, loosening type checks, or editing test expectations to match broken behavior.

## Red Flags - Stop and Correct Discipline Failures

| Rationalization | Reality |
| --- | --- |
| "Adding a null-check or fallback right where it crashes fixes the error." | That patches the Failure while corrupted state (Infection) keeps leaking. Trace back to the Defect owner. |
| "I already have a hunch; let me apply a quick fix before reproducing." | Unverified hunches waste rounds and mask root causes. Reproduce at the consumer and confirm the causal chain first. |
| "My first two patches almost worked; let me layer a third tweak." | Violates LATS 2-strike backtracking. Stop, revert only your own hunks safely, and test a rival hypothesis. |
| "I reran the failing test and it passed, so it was just transient flakiness." | A passing rerun never proves root cause or stability. Inspect ordering, shared state, or bound as unreproduced. |
| "I'll run `git checkout -- .` to clear my failed experiment." | Blanket resets destroy overlapping user edits. Revert only your exact hunks or use an isolated worktree. |
| "I'll add a 200ms `sleep` so the async test stops racing." | Sleeps mask races non-deterministically and slow CI. Synchronize on real lifecycle barriers or events. |
| "The user asked why the release failed, so I'll push a quick patch too." | Diagnosis authorizes `read` / `local-verify`, never `edit` or `publish`. Report findings and wait for authorization. |

## Exit Oracle & `NOT VERIFIED` Ledger

Diagnosis is complete only when:
1. The exact `Defect -> Infection -> Failure` chain (or proven environmental/runtime mismatch) is backed by concrete discriminating evidence—never mere speculation.
2. Rival hypotheses considered and ruled out (or still open) are explicitly documented.
3. If a fix was authorized, the original consumer passes its red->green regression oracle and sibling paths remain intact.
4. Any unreproducible symptom, unprobed environment (for example, prod concurrency or hardware architecture), or uneliminated rival is explicitly labeled **`NOT VERIFIED - <gap and reason>`**.
