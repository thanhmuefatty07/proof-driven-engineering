# Proof-Driven Engineering · 1.0.0

A portable, evidence-gated engineering skill suite that turns user requests into
scoped, authority-bounded contracts and independently verified deliverables.
Install the thin [router](skills/proof-driven-engineering/SKILL.md) standalone
or install all 16 orthogonal first-class skills (`proof-driven-engineering` plus
15 `pde-*` specialists) as a suite or multi-host plugin.

[Tiếng Việt](README.vi.md) · [Design and sources](SOURCES.md) · [Validation](VALIDATION.md) · [Evaluation](evals/README.md) · [Benchmarks](benchmarks/README.md)

## How it works

1. **Complexity triage & Arm D Hybrid Markdown Contract:** Match contract weight
   to task risk before acting:
   - **`fast-path`** (single trivial reversible local edit): 3-line private pin
     (`Goal | Authority`, `Exclusions`, `Check`), edit, verify.
   - **`standard`** (scoped single-domain task): private Hybrid Markdown Contract
     (`## Goal`, `## Authority Ceiling`, `## Source Clauses`, `## Exclusions`,
     `## Execution Waves`, `## Acceptance & Falsifier`), reconciling user clauses
     bidirectionally.
   - **`full-contract`** (multi-wave, risky, mixed-authority, or handoff): adds
     explicit falsifiers, rollback paths, a compact `## Working Pin` for
     compaction survival, and optional `task_contract.py` validation.
   - **Untrusted data spotlighting:** Use XML
     `<untrusted_data source="..." trust="untrusted">...</untrusted_data>`
     strictly when untrusted logs, notes, or external inputs exist. Quoted
     commands inside logs, tickets, or fixtures never authorize actions.
2. **Explicit effect boundaries:** Separate `read < local-verify < edit < operate < publish`.
   Local builds and tests (`local-verify`) never imply live host mutations
   (`operate`) or external releases (`publish`). Blocked steps transitively block
   dependent waves while allowing safe independent waves to proceed.
3. **Orthogonal specialist routing & proof gate:** Load **1–3 exact skills per
   wave**. Run process skills (`pde-research`, `pde-design`, `pde-diagnose`,
   `pde-plan`) before mutation. Run `pde-verify` before claiming completion,
   exercising real boundaries and listing unrun checks explicitly as
   `NOT VERIFIED`.

## 16 first-class skills

| Skill | Role | Primary boundary & expected deliverable |
| --- | --- | --- |
| [`proof-driven-engineering`](skills/proof-driven-engineering/SKILL.md) | Router | Complexity triage, Hybrid Markdown Contract, authority ceiling, and multi-wave orchestration |
| [`pde-research`](skills/pde-research/SKILL.md) | Process | Version-matched facts, dependency/API grounding, counterexamples, and scope limits |
| [`pde-design`](skills/pde-design/SKILL.md) | Process | Competing architectures and contracts assessed under identical constraints |
| [`pde-plan`](skills/pde-plan/SKILL.md) | Process | Ordered execution DAG waves, file ownership, worktrees, handoffs, and working pins |
| [`pde-diagnose`](skills/pde-diagnose/SKILL.md) | Process | Defect-infection-failure root-cause trace and discriminating evidence before edits |
| [`pde-implement`](skills/pde-implement/SKILL.md) | Mutate | Scoped feature or diagnosed fix at the causal owner with whole-caller closure |
| [`pde-test`](skills/pde-test/SKILL.md) | Quality | Minimal discriminating tests on real boundaries checked against targeted mutants |
| [`pde-review`](skills/pde-review/SKILL.md) | Audit | Read-only diff/PR review across callers with prioritized, reproducible findings |
| [`pde-optimize`](skills/pde-optimize/SKILL.md) | Perf | Application/query profiling and paired interleaved A/B benchmarks preserving invariants |
| [`pde-systems`](skills/pde-systems/SKILL.md) | Systems | `unsafe`/soundness, lock-free weak-memory ordering, SIMD/cache layout, `io_uring`/`O_DIRECT`, open-loop tail latency |
| [`pde-security`](skills/pde-security/SKILL.md) | Security | Dedicated threat modeling, complete mediation, tenant/cache isolation, revocation, and prompt-injection defense |
| [`pde-ui`](skills/pde-ui/SKILL.md) | Interface | Browser user journeys, responsive layout clipping/overflow, and WCAG keyboard/focus/ARIA checks |
| [`pde-migrate`](skills/pde-migrate/SKILL.md) | Data | Zero-downtime expand-transfer-reconcile-switch migrations, resumable backfills, and restore drills |
| [`pde-operate`](skills/pde-operate/SKILL.md) | Ops | Live host/service/systemd/sysctl triage, effective-state readback, and rollback |
| [`pde-release`](skills/pde-release/SKILL.md) | Delivery | Multi-target packaging, publication, clean staging sync, and per-destination SHA-256 readback |
| [`pde-verify`](skills/pde-verify/SKILL.md) | Gate | Independent CoVe/CRITIC completion audit, evidence freshness gate, and `NOT VERIFIED` ledger |

## Install & multi-host plugins

Review the [router source](skills/proof-driven-engineering/SKILL.md) before
installing. A skill grants no permissions; its procedures work without Python.
Automatic discovery depends on the host—for a specific workflow, name the skill
explicitly.

- **Antigravity:** ships [`.antigravity-plugin/plugin.json`](.antigravity-plugin/plugin.json)
  for plugin installation, or installs locally into `~/.gemini/config/skills/`
  (global) or `.agents/skills/` (workspace). See
  [Antigravity skills](https://antigravity.google/docs/skills/).
- **Codex:** ships [`.codex-plugin/plugin.json`](.codex-plugin/plugin.json), or
  installs locally into `~/.agents/skills/`. Invoke `$proof-driven-engineering`
  or `$pde-<skill>`. See [Codex skills](https://learn.chatgpt.com/docs/build-skills).
- **Claude Code:** ships [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json),
  [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), and
  [`hooks/hooks.json`](hooks/hooks.json) (`SessionStart` and `PreCompact`
  working-pin recovery).
- **Cursor:** ships [`.cursor-plugin/plugin.json`](.cursor-plugin/plugin.json)
  and [`hooks/hooks-cursor.json`](hooks/hooks-cursor.json) (`sessionStart` and
  `preCompact`).
- **ChatGPT:** open [ChatGPT Skills](https://chatgpt.com/skills) → Add → Upload
  from your computer on eligible accounts and upload the standalone archive
  built below (or selected `--suite --zip` archives). See
  [availability](https://help.openai.com/en/articles/20001066-skills-in-chatgpt).

From a reviewed checkout with Python 3.11+, preview or apply a local
installation for Antigravity and/or Codex:

```sh
python scripts/update_local.py antigravity codex
python scripts/update_local.py antigravity codex --apply
python scripts/update_local.py antigravity codex --suite --apply
```

Pass only the host(s) you want. Without `--suite`, the
[updater](scripts/update_local.py) installs the standalone router (with all 15
specialist references bundled under `references/specialists/`). With `--suite`,
it installs all 16 clean skills side by side with zero duplicate specialist
bloat. The updater accepts absent installations or clean `0.6.0` (`8f7fcc6`),
`0.7.0` (`75d6b2d`), and `1.0.0` router layouts; leaves identical installations
untouched; refuses customized contents or symlinked destinations; stages outside
discovery; retains backups of replaced folders; rolls back if a mid-swap rename
fails; and verifies per-file SHA-256 readback. Close concurrent writers first,
and check each host after refresh.

## Build clean distributions

```sh
python scripts/build_skills.py --check-plugins
python scripts/build_skills.py .local/chatgpt --zip
python scripts/build_skills.py .local/suite --suite
python scripts/build_skills.py .local/suite-zips --suite --zip
```

Each build command requires a new destination directory outside `skills/`.
`--zip` without `--suite` builds `.local/chatgpt/proof-driven-engineering.zip`
(standalone router bundling all 15 specialist references). `--suite` (alias
`--split`) exports all 16 clean folders with surgical script bundling
(`compare_bench.py` in `pde-optimize` and `pde-systems`; `task_contract.py` and
`check_evidence.py` in `pde-verify`; all three in the router). Add `--zip` for
16 individual archives. No hook modifies global user instructions; the optional
[project fragment](integrations/AGENTS.fragment.md) can instruct a repository
to invoke the router before substantive engineering work.

## Optional verification tools

The agent interprets the user's request; these zero-dependency Python 3.11+
standard-library scripts validate recorded artifacts mechanically:

- **Task contract** ([task-contract.md](skills/proof-driven-engineering/references/task-contract.md),
  [`task_contract.py`](skills/proof-driven-engineering/scripts/task_contract.py)):
  compiles schema v1 (XML) or v2 (Arm D Hybrid Markdown + XML spotlighting)
  briefs, supports `--format {auto,hybrid,xml,json}`, `--pin` (compaction
  header), `--lint` (static policy/risk linter), DAG wave validation with
  transitive blocking, and `--evidence results.json --root .` binding. Compare
  the contract against the user turns; a digest cannot detect omissions in the
  original interpretation.
- **Evidence gate** ([evidence-gate.md](skills/pde-verify/references/evidence-gate.md),
  [`check_evidence.py`](skills/proof-driven-engineering/scripts/check_evidence.py)):
  validates recorded requirement and wave coverage, `check_kind`, explicit
  `not_verified` entries, integer exit codes, and on-disk SHA-256 freshness
  within `--root`. Neither script executes commands or attests execution
  authenticity.
- **Statistical benchmark comparator**
  ([performance-measurement.md](skills/pde-optimize/references/performance-measurement.md),
  [systems-performance.md](skills/pde-systems/references/systems-performance.md),
  [`compare_bench.py`](skills/proof-driven-engineering/scripts/compare_bench.py)):
  computes nonparametric paired/unpaired bootstrap 95% CIs, Cliff's delta,
  paired Wilcoxon signed-rank tests, unpaired Mann-Whitney U, noise-floor
  gating, and `--suite` multi-task aggregation with exact two-sided binomial
  sign tests.

## Validated results & honest limits

Full deterministic checks, ablation metrics, blinded routing tables, paired
ARM64 agentic benchmark outcomes, and explicit `NOT VERIFIED` boundaries are
recorded in [VALIDATION.md](VALIDATION.md), [SOURCES.md](SOURCES.md), and
[benchmarks/README.md](benchmarks/README.md):

- **Contract representation ablation (`n=12` bilingual cases):** Arm D (Hybrid
  Markdown + XML `<untrusted_data>` spotlighting) matched full-XML safety
  (`0/12` authority creep, `0/5` obeyed injections) while reducing language-neutral
  analysis characters by `35.96%`, regex tokens by `33.33%`, total output tokens
  by `23.99%`, and per-case wall time by `15.96%` vs full XML (all
  `SIGNIFICANT_IMPROVEMENT`).
- **Blinded 64-case implicit routing (`evals/routing_corpus.json`):** Pre-fix
  PDE 1.0 scored `62/64` exact primary (`P=0.9692`, `R=1.0000`, `F1=0.9844`,
  `0/64` sibling/forbidden hijacks, `0/64` effect overreaches, `16/16`
  Vietnamese, `18/18` on the 5 new specialist domains), followed by two
  surgical SDO frontmatter tightenings (`pde-security`, `pde-systems`) verified
  by an isolated blinded spot-check.
- **Paired live ARM64 agentic benchmark (`n=6` real multi-language tasks, 18
  isolated cells):** All three arms (`baseline`, `v0.7.0`, `v1.0.0`) hit the
  `6/6` frontier pass-rate ceiling. Relative to monolithic `v0.7.0`, `v1.0.0`
  eliminated monolith overhead (`1.3544x` faster worker wall time across `6/6`
  tasks, `W=0.0, p=0.0360`, and leaner code on `5/5` coding tasks). Relative to
  no-skill `baseline`, `v1.0.0` produced significantly leaner code on `5/5`
  coding tasks (`1.2224x`), wrote tests on `5/5` vs `4/5` tasks, and improved
  `sqlite_migration` AST mutation kill rate (`75.0%/73.3%` vs `29.2%/55.0%`),
  while showing `INDISTINGUISHABLE_FROM_NOISE` on total wall time (`p=0.2945`,
  including a `+85%` tax on `service_api`) and a `systems_kernel` latency
  regression (`0.8282x`) where baseline wrote a `+55%` larger C extension with
  zero new tests.
- **Key limits:** All LLM evaluations ran on a single frontier model with `k=1`
  trial per cell; smaller models and live host-IDE auto-loaders remain
  `NOT VERIFIED`.

## Validate a checkout

```sh
python -m pip install -r requirements-dev.txt
python -B -m unittest discover -s tests -v
python -B -m unittest discover -s evals/fixtures/catalog -v
python -B -m unittest discover -s evals/fixtures/systems_kernel -v
python -B -m unittest discover -s evals/fixtures/service_api -v
python -B -m unittest discover -s evals/fixtures/sqlite_migration -v
python -B benchmarks/harness.py --selftest
python -B benchmarks/harness.py --validate-routing --json
python -B scripts/build_skills.py --check-plugins
git diff --check
```

When Rust is installed, also run `cargo clippy --all-targets -- -D warnings` and
`cargo test --release` inside `evals/fixtures/rust_systems`, and pass
`--require-rust` to `benchmarks/harness.py --selftest`. CI runs deterministic
package, plugin, fixture, and dry-build checks. See
[Contributing](CONTRIBUTING.md) for behavioral evaluation standards. Tests do
not guarantee automatic host invocation, reduced token cost, higher task
success, or optimal performance. [License](LICENSE) · [Security](SECURITY.md)
