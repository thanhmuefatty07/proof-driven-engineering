# Code Review Governance and Bounded PR Protocol

## Review Authority and Closure Contract
Signals: review authority, caller closure, removed lines, before gain, false positive, concrete finding
Path signals: *.py, *.rs, *.ts, *.js, *.go

Reviews stay `read` (or safe `local-verify`); never edit, rewrite commits, or publish. Inspect **removed (`-`) lines first** to catch dropped guards/auth/locks, then audit schemas/types, untouched callers/CLIs/serializers, tests/configs, relevant commits, and assumed load.

Prioritize bugs, security/tenant-cache/data-loss risks, races, compat breaks, missing sensitive tests, material speed regressions, and dead/duplicate code. Exclude pure style nits. Verify `before -> gain`, trace upstream guards, check **`already_fixed`** base state, and sweep siblings (`variant-analysis`). Format: `priority | file:line | trigger & preconditions | observed/expected | impact | evidence/repro | smallest owning fix`. Clean code -> `Ship.` with scope.

## Three-Round Bounded PR Review Protocol
Signals: three-round cap, PR rounds, hard stop, escalation, no budget reset
Path signals: .github/*, PR*

Cap agent discovery at **3 rounds** per logical PR: (1) one round = one consolidated batch (sub-reviewers/tools count in-round); (2) track PR ID, SHAs, round, scope, blockers in checkpoint; (3) Round 1 audits full scope + callers, Rounds 2–3 target new deltas/risks only; (4) rebases, force-pushes, fresh threads, rotated tools, or reopened PRs never reset count; (5) re-running gates or verifying a reported fix is targeted verification, not a new discovery round; (6) **hard stop after Round 3**—withhold approval and hand blockers to maintainer without relaxing mandatory gates.

## Blind and Fresh Reviewer Independence
Signals: blind audit, fresh reviewer, no anchoring, correlated errors
Path signals: tests/*, src/*

Give independent reviewers only diff, contract, and repo context—never bug counts, author rationalizations, or leading hints. Treat same-model repeated reviews as correlated; corroborate disputed claims against source and executable checks.

## Differential Pre-Merge Closure Audit
Signals: pre-merge, diff audit, stale callers, lockfile delta, secret leaks
Path signals: git*, lock*, pyproject.toml, Cargo.lock, package-lock.json

Audit full diff vs scope/exclusions, untouched callers/generated outputs, lockfile deltas (`pde-research` for unfamiliar deps), untracked scratch files, and zero secret/PII leaks.

## Epistemic Claim Discipline
Signals: epistemic verdict, confirmed, primitive, refuted, unclear, holds_if, NOT VERIFIED
Path signals: REPORT.md, REVIEW.md

Use 5 verdicts (`confirmed`, `primitive`, `refuted`, `not-applicable`, `unclear`; attach `holds_if`; forbid `severity` on `unclear`; keep `confidence` separate from `severity`) and separate claims: **`MEASURED`** (bench + units/samples/CI), **`VERIFIED within scope`** (observed run), **`SOURCE-BACKED`** (code/spec), **`INFERRED`** (unexecuted deduction + uncertainty), **`NOT VERIFIED - <reason>`**. Invoke `pde-verify` for formal evidence gating.

## Primary References
Signals: references, CoVe, CRITIC

- [Dhuliawala et al.: CoVe (2023)](https://arxiv.org/abs/2309.11495)
- [Gou et al.: CRITIC (2023)](https://arxiv.org/abs/2305.11738)
