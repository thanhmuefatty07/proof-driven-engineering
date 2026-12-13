---
name: pde-review
description: Use when performing a read-only review of a diff, commit, branch, pull request, or implementation for defects, risks, scale hazards, missing tests, or unnecessary complexity. Do not use for editing code, debugging incidents, adversarial security audits, or verifying your own final deliverables.
license: MIT
metadata:
  version: "1.0.0"
---

# PDE / Whole-Caller Differential Code & PR Review

Inspect changes with the rigor of the engineer on call when they break—without modifying the repository. Review defaults strictly to `authority_ceiling: read` (plus `local-verify` when running safe read-only checks): a review request authorizes inspection and reporting, NEVER editing source files, committing fixes, or merging. If the user requests "review and fix", complete the read-only review scope first, then hand off authorized edits to `pde-implement`.

## Decision Tree

```text
Code, diff, commit, branch, or PR review requested?
├── Check PR review round counter (same logical PR)
│   └── Already completed 3 coordinated agent review rounds?
│       └── STOP: do NOT start Round 4; report unresolved blockers and hand off to maintainer.
├── Scope target (named PR/branch/files, else uncommitted diff, else HEAD commit)
├── Read the diff AND every connected caller/callee/test/config OUTSIDE the diff
│   └── Identify expected production load from README/deploy config (state assumed load explicitly).
├── Audit along the 6-Axis Concrete-Case Rubric (Bug -> Risk -> Scale -> Missing Test -> Speed -> Lean)
│   └── Concrete-Case Gate: verify exact trigger + rule out benign explanations/upstream guards
└── Deliver prioritized plain-language findings, Verdict, Lean savings, and NOT VERIFIED boundaries.
```

## 1. Read Beyond the Diff (Whole-Caller Closure)

Reviewing only changed hunks misses the highest-severity defects:
- **Trace the real data flow:** Follow inputs from external entry points through changed functions, persisted state, caches, serializers, and external outputs.
- **Grep every untouched caller:** Whenever a function signature, default parameter, status enum, return shape, exception type, or side-effect ordering changes, search the entire codebase for EVERY caller—including untouched CLI wrappers, exports, background jobs, tests, and fixtures.
- **Anchor scale judgments to real load:** Read deployment configs, docs, or manifests to determine whether the code serves a single local invocation or concurrent multi-tenant requests, and state your assumed load explicitly in the review.

## 2. The 6-Axis Concrete-Case Rubric (Priority Order)

Evaluate every change strictly in descending order of operational impact:

| Priority | Axis | What to Catch |
| --- | --- | --- |
| 1 | **Bug** | Wrong outputs, crashes, boundary values (`below / at / above` every threshold, empty, zero, last element, rounding, timezones), broken untouched callers, or fixing one caller while leaving the shared defect owner broken. |
| 2 | **Risk** | Trust-boundary validation gaps, injection/weak randomness/secret exposure, cross-tenant or revoked-principal authorization bypasses (including warm caches), swallowed errors, non-atomic write ordering, missing transactions, data loss. |
| 3 | **Scale** | Works for one user, fails at expected load: check-then-act races, unbounded memory/cache growth, N+1 queries, $O(N^2)$ scans on large inputs, per-process state that must be shared across workers. |
| 4 | **Missing Test** | Risky new or changed logic (branching rules, parsers, money/numeric logic, security checks, persistence writes, bugfixes) with no discriminating test that fails when the behavior breaks. Focus on sensitive proof, not vanity coverage. |
| 5 | **Speed** | Material latency or throughput regressions (`Should fix` for major slowdowns; `Nice to have` for small hot-loop wins unless latency-critical). |
| 6 | **Lean Cuts** | Dead code, unused options/flags, re-implemented helpers when the repo already provides one (cite exact path), stdlib-replaceable code or new dependencies added for a few lines, single-implementation abstractions, duplicated code that must change together, or functions mixing unrelated jobs (split by responsibility, never arbitrary line count). |

## 3. Concrete-Case Gate & Benign-Explanation Audit

Before emitting any finding, verify it against four strict filters:
1. **Concrete trigger mandatory:** State an exact input, state, or interleaving that produces a concrete wrong result. No concrete case -> no finding.
2. **Confirm from source:** Re-read surrounding code to verify the broken caller actually exists, the variable can genuinely be empty/null/out-of-range, and no upstream guard already blocks the path.
3. **Respect documented shortcuts:** An explicit `shortcut: <limit>, <upgrade trigger>` comment is a conscious trade-off, not a defect—unless the expected load already exceeds the documented limit.
4. **Zero filler or manufactured flaws:** Exclude pure style preferences, vague "consider X" worries, and speculative future-proofing. If no real defect exists, report **no findings** cleanly along with exactly what was checked and what remains unverified.

## 4. Three-Round Logical PR Cap & Blind Reviewer Protocol

Detailed governance lives in [review-verification.md](references/review-verification.md):
- **3-Round Cap:** Limit the same logical PR to at most **3 coordinated agent-led review rounds** (all subagent and specialized-tool outputs count inside the active round, never as hidden extra budgets).
  - Round 1 covers the full affected diff and caller closure.
  - Rounds 2–3 are optional and require new code deltas, concrete unexamined risks, or new evidence—never re-auditing unchanged code for polish.
  - Rebasing, force-pushing, rotating reviewers, changing roles, or opening a replacement PR for the same logical change NEVER resets the counter.
  - After Round 3, stop agent review loops, keep unresolved blockers and untested scope explicit, withhold approval/merge readiness, and hand the decision to the maintainer.
- **Blind / Fresh Reviewer Protocol:** When delegating an independent review, pass only the realistic diff, contract, and repository context—NEVER leak expected bug counts, prior hints, or leading prompts that bias the reviewer.

## 5. Actionable Review Output Format

Lead with findings in clear, direct language (explaining specialized terms on first use when helpful):
1. **`What this change does:`** 2–3 concise sentences + explicitly stated assumed load.
2. **Grouped, sequentially numbered findings** (skip empty groups; numbering across groups lets the user say *"fix 1 and 4"*):
   - **`Must fix`** (bugs, security/data-loss risks, breaks at expected load)
   - **`Should fix`** (risky untested logic, real slowdowns, duplication, mixed-responsibility functions, unnecessary code)
   - **`Nice to have`** (small speed wins, cleaner concise forms)
   - Each finding contains: `title` + `file:line`, **Context**, **Concrete Problem & Trigger**, **Smallest Owning Fix Direction** (prefer fixes that delete code rather than adding layers), and **Impact if Skipped** + evidence/repro status.
3. **Closing summary:**
   - `Verdict:` `Ship.` OR `Fix <numbers> before merging.` OR `Blocked / Hand off (Round 3 cap reached).`
   - `Lean:` `-<N> lines removable.` (include when lean findings exist)
   - `NOT VERIFIED:` explicit list of unexercised boundaries, unrun suites, or missing runtime environments.

## Red Flags - Stop and Correct Discipline Failures

| Rationalization | Reality |
| --- | --- |
| "The diff looks clean on its own; grepping untouched callers is overkill." | Untouched callers breaking on changed signatures/enums are top review catches. Always read connected callers. |
| "I didn't find bugs, so I'll add 3 stylistic suggestions to look thorough." | Manufactured style nits erode signal and waste review rounds. Report `Ship` with checked scope when clean. |
| "I spotted an easy one-line bug while reviewing, so I'll patch it right now." | Review defaults to `read`. Never silently mutate files inside a read-only review. |
| "This might be an edge case someday; I'll write 'Consider checking X'." | Vague worries fail the Concrete-Case Gate. Prove a concrete trigger or omit it. |
| "The author rebased after Round 3, so I'll run a fresh Round 4 review." | Rebases and new agents never reset the 3-round logical PR cap. Stop and hand off unresolved risks. |
| "I'll tell my subagent reviewer which 2 bugs to look for." | Anchoring breaks blind review independence. Supply only the diff, contract, and codebase context. |

## Exit Oracle & `NOT VERIFIED` Ledger

A review is complete only when:
1. Diff AND whole connected caller/consumer closure were inspected with zero unauthorized file edits.
2. Every reported finding passes the Concrete-Case Gate and benign-explanation check, ordered strictly by severity and numbered sequentially.
3. Logical PR round count respects the 3-round ceiling.
4. Scope checked vs unexercised boundaries (unrun tests, unavailable target OS/load, external providers) are explicitly labeled **`VERIFIED within scope`**, **`INFERRED`**, or **`NOT VERIFIED - <gap and reason>`**.
