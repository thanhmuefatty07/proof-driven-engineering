# Code Review Governance and Bounded PR Protocol

## Review Authority and Closure Contract

A code, diff, or pull-request review authorizes read-only inspection and safe local verification checks (`authority_ceiling: read` or `local-verify`); it NEVER authorizes editing tracked source files, rewriting commits, or publishing. Confirm exact review scope (named PR, branch, commits, files, or working-tree diff) and inspect the complete affected dependency and contract closure:
- Authoritative type, schema, and interface definitions,
- Every caller and downstream consumer of modified functions, enums, return shapes, defaults, or exceptions—including files completely outside the diff,
- Corresponding tests, fixtures, configuration files, and generated-artifact boundaries,
- Relevant commit history when explaining a regression,
- Expected operational load inferred from deployment configs or repository documentation (disclosed explicitly).

Prioritize concrete behavioral defects, security and authorization failures, data-loss and concurrency hazards, backwards-compatibility breaks, missing discriminating tests, material performance regressions, and removable complexity. Exclude stylistic taste without concrete operational impact. Always test a credible benign explanation before raising a finding—confirming whether upstream guards actually cover every entry path or leave a bypass open.

Each actionable finding records:

`priority | file:line | concrete trigger & preconditions | observed/expected behavior | operational impact | evidence or reproduction | smallest owning fix direction`

Order findings strictly by exposure and impact, mark inferences and unverified assumptions explicitly, and prefer fixes that simplify or delete code over fixes that add layers. When no real defect exists, report zero findings transparently alongside the inspected scope, executed checks, and remaining verification limits. Never manufacture findings merely to appear adversarial.

## Three-Round Bounded PR Review Protocol

For the same logical pull request or change set, allow at most **three coordinated agent-led review rounds**:
1. **Definition of a round:** One bounded discovery pass ending in one consolidated findings batch. Findings produced by helper agents, sub-reviewers, or automated static/lint tools belong to that round—never separate uncounted budgets.
2. **State tracking:** Record PR identity, reviewed base/head revisions, current round number, inspected scope, findings, and unresolved risks in the active task checkpoint (`pde-plan`). Reconcile prior review history before launching another pass; missing chat history is never proof of a fresh budget.
3. **Round discipline:**
   - **Round 1** audits the full affected scope and connected caller closure.
   - **Rounds 2 and 3** are optional and require new code deltas, a concrete previously unexamined risk, or new empirical evidence; target strictly the delta and its affected contracts. Re-reading an unchanged diff for stylistic perfection does not qualify as a valid pass.
4. **No budget resets:** Rebasing, amending commits, opening a fresh conversation thread, rotating to a different model/reviewer/tool, or closing and reopening an equivalent PR for the same logical change NEVER resets the 3-round counter.
5. **Verification vs new discovery:** Re-running mandatory test gates and checking whether an exact reported finding was fixed constitute targeted verification, not authorization to launch open-ended discovery rounds.
6. **Hard stop after Round 3:** Stop all agent-led discovery cycles after Round 3. Keep unresolved blockers, unverified boundaries, and invalidated contracts completely explicit, withhold approval or merge-readiness claims, and hand the decision with full evidence to the user or human maintainer. Never launch a fourth round or silently downgrade unresolved risks into a pass.

The 3-round cap limits repetitive agent review loops—it NEVER relaxes mandatory test suites, security boundaries, or correctness requirements.

## Blind and Fresh Reviewer Independence

When dispatching an independent reviewer (human or agent):
- Provide the realistic change set, repository context, contract requirements, and authorization ceiling (`read` / `local-verify`).
- **Do not leak** expected findings, prior bug counts, author rationalizations, or leading hints ("confirm this looks good" or "check line 42 for a race").
- Treat multiple reviews from the same model and framing as correlated signals rather than independent proof; corroborate disputed findings directly against source code and executable checks (`pde-test` / `pde-verify`).

## Differential Pre-Merge Closure Audit

Before declaring a change ready (or handing off to `pde-verify` for final completion sign-off), verify the complete closure across:
- Full diff vs requested scope and active exclusions,
- Untouched callers, stale references, and generated-source consistency,
- Lockfile and dependency deltas (routing unfamiliar additions through `pde-research`),
- Tracked files, unintended scratch outputs, private data/secret leaks, and workflow log output.

## Epistemic Claim Discipline

Maintain strict epistemic separation in every review verdict:
- **`MEASURED`:** Quantified latency, throughput, memory, or scaling result with workload, units, sample count, and dispersion.
- **`VERIFIED within scope`:** Confirmed by executed checks or concrete runtime reproduction within the stated boundary.
- **`SOURCE-BACKED`:** Grounded directly in inspected code, specifications, or authoritative documentation.
- **`INFERRED`:** Reasoned deduction from inspected code without runtime execution, stating residual uncertainty.
- **`NOT VERIFIED - <check and reason>`:** Any unexercised path, unrun test suite, missing target platform/load, or uninspected consumer.

Never upgrade self-review, static scanner silence, or a synthetic mock test into production readiness. For full requirement-to-evidence binding and hash-freshness gating, invoke `pde-verify`.

## Primary References

- [Chain-of-Verification (CoVe, Dhuliawala et al., 2023)](https://arxiv.org/abs/2309.11495)
- [CRITIC: Large Language Models Can Self-Correct with Tool-Interactive Critiquing (Gou et al., 2023)](https://arxiv.org/abs/2305.11738)
