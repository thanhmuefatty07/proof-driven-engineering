# Independent Verification, Evidence Gate & Anti-Overclaim Reference

## 1. CoVe (Chain-of-Verification) & CRITIC Extrinsic Primacy
Signals: CoVe, CRITIC, falsifier, independent verification, extrinsic tool
Path signals: tests/*, scripts/*, REPORT.md

(1) **CoVe:** Decompose claims into atomic independent questions grounded in original requirements/exclusions (never candidate prose) and answer from fresh disk/command observations. (2) **CRITIC:** Prefer extrinsic deterministic tools (compilers, runners, CLIs, hashes, benchmarks) over LLM self-critique; actively falsify claims (confirm tampered inputs, missing requirements, or injected bugs fail).

## 2. Oracle-to-Claim Matching Matrix
Signals: oracle matching, claim category, invalid substitute, falsification
Path signals: tests/*, benchmarks/*

| Claim Category | Valid Decisive Oracle | Insufficient Substitute |
| --- | --- | --- |
| **Correctness** | Red->green regression + real caller/consumer run | Code read only; mocking target |
| **Multi-Version/Arch** | Fresh run per claimed runtime/OS/arch + raw exits | Local pass extrapolated |
| **Security / AuthZ** | Positive permitted + negative cross-tenant/revoked/tamper | SAST 0 alerts; happy path only |
| **Performance** | Equivalence + interleaved paired A/B (`compare_bench.py`) | Single run; mean without p99 |
| **UI / A11y** | Real browser journey, overflow, keyboard/focus, screenshot | Clean `tsc`/build; jsdom only |
| **Migration** | Multi-conn v1/v2, interrupt+resume, exact sum/hash, WAL restore | `COUNT(*)` alone; untested backup |
| **Delivery / Sync** | Per-target SHA-256/rev readback + isolated exercise | HTTP 200 or `cp` exit 0 alone |
| **Agent / Skill** | Isolated blind run + deterministic grading oracle | Grepping `SKILL.md`/YAML alone |

## 3. Stale-Evidence Invalidation & Steering Reconciliation
Signals: stale evidence, invalidation, steering, flaky retry, post-edit proof
Path signals: .local/*, git*

Any edit to code, tests, fixtures, configs, or lockfiles invalidates all prior checks touching those bytes or downstream consumers—rerun fresh. On steering/narrow cancellation, keep unchanged valid checks, re-verify edited clauses, confirm cancelled items stayed untouched. Never rerun unchanged flaky tests hoping for green.

## 4. Machine-Checked Evidence Gate (`check_evidence.py` & `task_contract.py`)
Signals: check_evidence, task_contract, evidence JSON, contract_sha256, trust limits
Path signals: .local/evidence.json, .local/brief.json, *check_evidence.py

```sh
python <pde-root>/skills/proof-driven-engineering/scripts/check_evidence.py .local/evidence.json --root .
python <pde-root>/skills/proof-driven-engineering/scripts/task_contract.py .local/brief.json --evidence .local/evidence.json --root .
```

### Strict Evidence JSON Structure (v1 & PDE 1.0 v2 Compatible)
```json
{
  "schema_version": 1,
  "goal": "Exact requested outcome",
  "contract_sha256": "<64-char-lowercase-sha256>",
  "requirements": [{"id": "R1", "checks": ["unit-pos", "authz-neg"]}],
  "checks": [
    {"id": "unit-pos", "status": "pass", "check_kind": "positive", "command": "python -m unittest tests/test_svc.py", "exit_code": 0, "inputs": {"src/svc.py": "<sha256>", "tests/test_svc.py": "<sha256>"}},
    {"id": "authz-neg", "status": "pass", "check_kind": "negative", "command": "python -m unittest tests/test_authz.py", "exit_code": 0, "inputs": {"src/authz.py": "<sha256>", "tests/test_authz.py": "<sha256>"}}
  ],
  "not_verified": [{"boundary": "live prod IdP", "reason": "local read-only scope"}]
}
```

### Exact Gate Enforcement Rules & Trust Limits
- **Mechanical failures:** Missing/duplicate IDs, empty `inputs`, status != `"pass"`, nonzero/non-int `exit_code`, unsafe/absolute/backslash paths, escaping symlinks, bad SHA-256 hex, stale disk hash mismatch, unresolved `blocked_by` (exit `2`), or mismatched `goal`/`contract_sha256`/bindings under `task_contract.py --evidence`.
- **Trust limits (never overclaim exit `0`):** Neither script executes commands, attests execution, detects omitted requirements, catches weak assertions, or validates report prose; standalone `check_evidence.py` ignores `contract_sha256`. Exit `0` is a local freshness/coverage guard only.

## 5. Pre-Completion Hygiene & Anti-Overclaim Audit
Signals: pre-completion hygiene, diff audit, secret scan, epistemic ledger, PASS, BLOCKED
Path signals: .github/*, REPORT.md

Check: (1) `git diff`/`git status` for unintended edits, scratch files, lockfile drift; (2) caller closure; (3) zero secrets/PII; (4) honest 5-level labels (`MEASURED`, `VERIFIED within scope`, `SOURCE-BACKED`, `INFERRED`, `NOT VERIFIED - <reason>`); (5) explicit `PASS`, `PASS WITH LIMITS`, or `BLOCKED`.

## Primary References
Signals: references, CoVe, CRITIC

- [Dhuliawala et al.: CoVe (2023)](https://arxiv.org/abs/2309.11495) | [Gou et al.: CRITIC (2023)](https://arxiv.org/abs/2305.11738)
