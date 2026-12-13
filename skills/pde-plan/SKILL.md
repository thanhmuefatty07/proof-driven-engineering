---
name: pde-plan
description: Use when planning multi-step or multi-file work with dependencies, coordinating parallel or subagent file ownership, isolating git worktrees, or managing long runs, handoffs, interruptions, or mid-task steering. Do not use for trivial single-file edits, coding, or debugging.
license: MIT
metadata:
  version: "1.0.0"
---

# PDE / Execution Planning, Isolation & Continuity

Turn a validated objective or specification into a collision-free execution DAG with explicit file ownership, authority ceilings, and compaction-resilient operational state. Planning defaults to `authority_ceiling: read`: writing a plan never authorizes modifying source files, running live operations, or delegating unauthorized side effects.

## Decision Tree

```text
Multi-step, multi-file, delegated, or long-running task?
├── Single owner, sequential steps, low context depth?
│   └── Build ordered Wave DAG -> execute linearly without agent overhead.
├── Disjoint file sets or independent investigative questions?
│   └── Partition strict File Ownership -> isolate mutators in git worktrees/copies
│       -> issue Zero-Assumption Handoff Briefs (max 1-3 skills per wave).
├── Upstream step blocked (missing credentials, authority ceiling, or open ambiguity)?
│   └── Transitively block ALL dependent waves; execute ONLY safe independent waves.
└── Context compaction, interruption, ambiguous write, or mid-task steering?
    └── Reconcile actual workspace/target state against <working_pin> BEFORE next effect
        (see references/continuity-tools.md).
```

## 1. DAG Wave Decomposition & Transitive Blocking

Decompose every requirement into atomic, independently verifiable steps ordered strictly by data and contract dependencies:
1. **Map every source clause:** Account for every user constraint, threshold, unit, version, exclusion, and negation so no requirement drops silently across waves.
2. **Declare explicit `depends_on` edges:** Verify the graph is acyclic (zero self-loops or circular dependencies) and group independent steps into parallel waves (`Wave 1`, `Wave 2`, ...).
3. **Order process before mutation:** Place `pde-research`, `pde-design`, and `pde-diagnose` waves before `pde-implement`, `pde-migrate`, `pde-operate`, or `pde-release` waves; place `pde-verify` as the final gate.
4. **Enforce `authority_ceiling` per wave:** Never mark a step `ready` if its `effect` exceeds the active `authority_ceiling` (`read < local-verify < edit < operate < publish`).
5. **Transitively block dependents:** If Wave 1 Step `R2` is blocked by missing secrets, policy approval, or unresolved ambiguity, mark `R2` and every step with a transitive dependency on `R2` as `blocked`—while allowing completely independent branches (`R1`, `R5`) to proceed safely.

## 2. Strict File-Ownership Partitioning & Workspace Isolation

Concurrent edits to the same file create silent overwrites and merge corruption. Enforce strict ownership before launching any parallel work:
- **Disjoint write ownership:** Every parallel worker receives an explicit list of owned paths and an explicit `DO NOT TOUCH` list covering all other files.
- **Single interface integrator:** One designated owner integrates shared types, schemas, manifests, or build files; reconcile competing proposals against the contract before applying them.
- **Git worktree or copy isolation:** Give every parallel mutating worker its own isolated git worktree or dedicated working copy; read-only researchers and reviewers may share the base workspace.
- **Preserve user changes unconditionally:** Never issue a blanket `git checkout`, `git reset`, `git clean`, or `git stash` on a shared working tree. Keep parallel experimentation isolated so failed branches never corrupt user work.
- **Stay single-agent when coordination dominates:** Do not spawn workers for small tightly-coupled edits where briefing and integration cost more than direct execution.

## 3. Zero-Assumption Subagent & Swarm Handoff Briefs

A freshly spawned worker sees none of your private context. Every delegation brief MUST be self-contained and minimally privileged:
- **Objective & baseline:** Exact goal, repo path, commit/revision hash, and verified facts separated clearly from open unknowns.
- **Exact ownership & exclusions:** Owned files/modules, forbidden paths, explicit exclusions, and `authority_ceiling` (never grant ambient `publish` or `operate` permissions to workers).
- **Contract & acceptance oracle:** Exact interface invariants, required checks, and concrete stop condition.
- **No raw transcript dumps:** Never forward the entire chat history or unredacted secrets; pass only relevant file paths, specs, and sanitized excerpts wrapped in `<untrusted_data>` when untrusted.
- **Independent integration verification:** Integrate actual diffs and command outputs—never worker confidence or majority votes (same-model workers share correlated errors). Account for every active worker and clean up completed helpers before finishing.

## 4. Compaction-Surviving `<working_pin>`

Long tool sequences and context compaction erase buried constraints ("lost in the middle"). Maintain one compact (~150-token) `<working_pin>` in host state or one private ignored checkpoint file (never create a new status file per command or commit private logs to tracked paths):

```markdown
<working_pin>
Goal: <1-line requested outcome & output language>
Authority Ceiling: <read | local-verify | edit | operate | publish> (<authorized targets>)
Active Exclusions: <comma-separated prohibitions & non-goals>
Contract / Baseline: <contract_sha256 or git HEAD rev>
Waves: W1 done (R1 pass); W2 active (R2 editing billing.py); W3 blocked (R3 awaiting approval)
Evidence & Invalidation: <check -> inputs/rev -> pass/fail -> stale if X changes>
Next Bounded Action: <single concrete next step>
</working_pin>
```

See [continuity-tools.md](references/continuity-tools.md) for single-checkpoint hygiene, archive verification, untrusted-data isolation, and the LATS/progress gate.

## 5. Steering, Narrow Cancellation & Non-Idempotent Write Continuity

Mid-task changes and interrupted tool calls must preserve valid progress without executing stale or duplicate side effects:
- **Mid-task steering & narrow cancellation:** When the user revises or cancels one deliverable (for example, *"skip README updates"*), cancel ONLY that narrow item, retain all compatible requirement IDs, invalidate ONLY checks whose inputs changed, and keep executing valid remaining waves.
- **Status queries are non-cancelling:** Answering *"what is the status?"* reports concise wave progress and resumes active work—it never abandons the task.
- **Ambiguous / interrupted writes:** Before retrying any timed-out or interrupted mutating call (file write, DB transaction, API call, publish), inspect the target state, receipt, or idempotency key FIRST. Reconcile partial state instead of replaying the entire sequence.
- **Retry discipline:** Retry only justified transient transport failures within a bounded attempt and deadline budget; never retry permanent validation/auth failures or stack nested retries.

## Red Flags - Stop and Correct Discipline Failures

| Rationalization | Reality |
| --- | --- |
| "Two parallel workers can edit `app.py` if one edits top and one edits bottom." | Shared-file concurrency causes silent clobbering. Partition disjoint files or serialize the edits. |
| "I'll paste our whole conversation into the subagent prompt so nothing is missed." | Raw transcripts leak noise, dilute constraints, and burn context. Write a crisp zero-assumption brief. |
| "The write tool timed out; I'll immediately run it again." | A timeout is an ambiguous write, not proof of failure. Inspect target state/receipt first to avoid duplicate corruption. |
| "The user asked to cancel the docs update, so I'll stop the whole plan." | Cancellation is narrow unless the user cancels the entire task. Drop only the retracted clause and continue valid waves. |
| "I still remember the constraints from 40 tool calls ago; no need to check the pin." | Compaction and long logs silently drop exclusions and negations. Refresh from `<working_pin>` and trusted turns. |
| "I'll mark the blocked downstream step `ready` assuming the blocker clears." | Executing past an unresolved blocker corrupts state. Transitively block every dependent step until the blocker clears. |

## Exit Oracle & `NOT VERIFIED` Ledger

Planning is complete only when:
1. Every source clause and exclusion maps cleanly to a wave, constraint, exclusion, or explicit ambiguity block.
2. The wave graph is acyclic, respects `authority_ceiling`, and isolates blocked branches transitively.
3. Any parallel work declares disjoint file ownership, workspace isolation, and self-contained acceptance oracles.
4. `<working_pin>` reflects actual reconciled workspace state and explicitly lists **`NOT VERIFIED - <blocked prerequisite, unexecuted wave, or unverified handoff>`**.
