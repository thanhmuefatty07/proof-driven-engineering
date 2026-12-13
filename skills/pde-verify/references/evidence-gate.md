# Independent Verification, Evidence Gate & Anti-Overclaim Reference

Use this reference alongside `pde-verify` when auditing completion claims, pre-release sign-off bundles, benchmark assertions, or evidence records before declaring work complete.

## 1. CoVe (Chain-of-Verification) & CRITIC Extrinsic Primacy

Verification fails whenever a verifier merely re-reads the author's summary or runs tautological checks that mirror implementation assumptions. Combine two empirically grounded safeguards:

1. **CoVe Factored Verification (Dhuliawala et al., 2023):**
   - Extract each atomic claim from the deliverable or sign-off bundle (e.g., "passes Python 3.11–3.15", "0 warnings on ARM64", "all requirements covered", "zero regressions").
   - Formulate **independent verification questions** grounded directly in the original requirements, contract clauses, and explicit exclusions — NOT copied from the candidate's narrative.
   - Answer each question independently using fresh primary observations (files on disk, executed commands, raw logs) before synthesizing the final pass/fail judgment.
2. **CRITIC Extrinsic Tool Primacy (Gou et al., 2023):**
   - Prefer deterministic extrinsic tools (compilers, interpreters, test runners, CLI binaries, immutable differential oracles, hash utilities, benchmark comparators) over subjective LLM self-critique.
   - A second model's prose approval without new extrinsic evidence establishes nothing.
   - Actively seek a **falsifier** for every consequential claim: test whether the gate actually fails when an input is tampered, a requirement is omitted, or a bug is injected.

## 2. Oracle-to-Claim Matching Matrix

Every claim requires an oracle capable of falsifying it at its true boundary:

| Claim Category | Valid Decisive Oracle | Insufficient / Invalid Substitute |
| --- | --- | --- |
| **Correctness / Bugfix** | Regression test failing before fix and passing after; real caller/consumer integration check | Reading source code only; mocking out the component under test |
| **Multi-Version / Cross-Arch** | Fresh execution on each claimed interpreter/OS/CPU architecture with raw exit codes | Passing on one local runtime and extrapolating to others |
| **Security / AuthZ** | Positive permitted test AND negative cross-tenant/revoked/tampered denial test | SAST/scanner returning 0 alerts; positive-only happy-path test |
| **Performance / Latency** | Equivalent-work check + interleaved paired A/B benchmark gated by `compare_bench.py` | Single wall-clock run; microbenchmark extrapolated to service capacity; mean without p99 |
| **UI / Accessibility** | Real browser/renderer journey, viewport overflow check, keyboard/focus & inspected screenshot | Clean `tsc`/`vite build`; jsdom unit test claiming layout safety |
| **Migration / Recovery** | Separate-connection concurrent v1/v2 test, interrupted+resumed backfill, exact sum/checksum oracle, WAL-safe restore drill | Row count equality (`COUNT(*)`) alone; untested backup file |
| **Delivery / Sync** | Per-target SHA-256/revision readback + clean-staging load/exercise check | Upload HTTP 200 or `cp` exit code 0 alone |
| **Agent / Skill Behavior** | Real isolated execution against blind inputs and deterministic grading oracle | Grepping `SKILL.md` text or validating YAML schema alone |

## 3. Stale-Evidence Invalidation & Steering Reconciliation

Track exact file/scope dependencies for every verification check:
- **After any code, test, fixture, config, or lockfile edit:** Invalidate every prior check whose input set includes a modified byte or downstream consumer, and re-run them fresh.
- **After user steering, added constraints, or narrow cancellations:** Retain valid checks whose obligations and input bytes are completely unchanged; re-verify all modified clauses and confirm cancelled items were neither mutated nor falsely marked complete.
- **Zero flaky-retry laundering:** Never rerun an unchanged failing test repeatedly until it passes by chance, and never silence warnings, linters, or tests just to produce a green exit code. Read every failure and warning, including pre-existing ones observed during the run.

## 4. Machine-Checked Evidence Gate (`check_evidence.py` & `task_contract.py`)

For substantive, multi-requirement, or handoff deliverables, store a strict JSON evidence record in an approved private/gitignored local directory (never commit transient secrets or local artifacts) and validate from the target project root:

```sh
python scripts/check_evidence.py .local/evidence.json --root .
python scripts/task_contract.py .local/brief.json --evidence .local/evidence.json --root .
```

### Strict Evidence JSON Structure (v1 & PDE 1.0 v2 Compatible)
```json
{
  "schema_version": 1,
  "goal": "Exact current requested outcome",
  "contract_sha256": "64-char-lowercase-sha256-from-task-contract",
  "requirements": [
    { "id": "R1", "checks": ["unit-positive", "authz-negative"] }
  ],
  "checks": [
    {
      "id": "unit-positive",
      "status": "pass",
      "check_kind": "positive",
      "command": "python -m unittest tests/test_service.py",
      "exit_code": 0,
      "inputs": {
        "src/service.py": "64-character-lowercase-sha256",
        "tests/test_service.py": "64-character-lowercase-sha256"
      }
    },
    {
      "id": "authz-negative",
      "status": "pass",
      "check_kind": "negative",
      "command": "python -m unittest tests/test_authz_denial.py",
      "exit_code": 0,
      "inputs": {
        "src/authz.py": "64-character-lowercase-sha256",
        "tests/test_authz_denial.py": "64-character-lowercase-sha256"
      }
    }
  ],
  "not_verified": [
    { "boundary": "live production IdP", "reason": "local read-only verification scope" }
  ]
}
```

### Exact Gate Enforcement Rules & Trust Limits
- **What fails the gate mechanically:** Missing/duplicate IDs, empty `inputs`, non-`"pass"` status, nonzero or non-integer `exit_code`, unsafe/absolute/Windows-backslash paths, symlinks resolving outside `--root`, malformed SHA-256 hex, any input file whose current on-disk bytes differ from its recorded SHA-256, unresolved `blocked_by` items (exit `2`), or mismatched `goal` / `contract_sha256` / requirement-to-check bindings when bound via `task_contract.py --evidence`.
- **Optional v2 enrichments:** `check_kind` (`positive`, `negative`, `mutation`, `differential`, `readback`) and explicit `not_verified` boundary disclosures strengthen auditability while maintaining full v1 compatibility. Never embed credentials in `command` strings.
- **Explicit trust limits (CRITICAL — never overclaim exit code `0`):**
  1. Neither `check_evidence.py` nor `task_contract.py` executes any recorded command or attests that it actually ran.
  2. Standalone `check_evidence.py` checks self-declared requirements and does not compare `contract_sha256`; use `task_contract.py --evidence` to bind against a predeclared contract.
  3. Neither script can detect requirements accidentally omitted from the brief, weak/tautological test assertions, concurrent writes after reading, or false prose claims in a final report.
  4. Passing the script is a **local workflow freshness/coverage guard**, NOT proof of correctness, security, or production readiness.

## 5. Pre-Completion Hygiene & Anti-Overclaim Audit

Before signing off on any deliverable, perform a final five-point audit:
1. **Diff & ownership inspection:** Inspect full `git diff` and `git status` for unintended edits, unowned files, generated-file drift, temporary scratch files, or accidentally modified lockfiles.
2. **Caller & consumer closure:** Verify renamed symbols, changed schemas, or updated interfaces did not leave broken untouched callers, exports, or docs behind.
3. **Secrets & privacy check:** Verify zero credentials, API tokens, private customer data, or internal local logs entered tracked files, error messages, workflow logs, or uploaded artifacts.
4. **Honest epistemic labeling:** Distinguish strictly across five levels in every final summary:
   - `MEASURED` — quantified benchmark/metric with workload, units, sample size, dispersion, and statistical interval.
   - `VERIFIED within scope` — directly observed passing test/command execution within stated boundaries.
   - `SOURCE-BACKED` — verified against authoritative documentation, specs, or pinned versions.
   - `INFERRED` — logical deduction from verified facts with explicit residual uncertainty.
   - `NOT VERIFIED - <check and reason>` — every unexecuted boundary, missing sanitizer/tool, untested architecture, or excluded live environment.
5. **Final disposition:** Issue an explicit `PASS`, `PASS WITH LIMITS`, or `BLOCKED` verdict. Never upgrade self-review, scanner silence, synthetic fixtures, or an exit-`0` evidence check into a guarantee of universal safety, optimality, or production readiness.

## Primary References

- [Dhuliawala et al.: Chain-of-Verification Reduces Hallucination in Large Language Models (CoVe, 2023)](https://arxiv.org/abs/2309.11495)
- [Gou et al.: CRITIC — Large Language Models Can Self-Correct with Tool-Interactive Critiquing (2023)](https://arxiv.org/abs/2305.11738)
