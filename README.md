# Proof-Driven Engineering · 3.0.0

A portable, evidence-gated **Multi-Model Deterministic Skill OS** engineered
with plain-imperative ASD-STE100 workflows, three zero-dependency Python 3.11+
stdlib sidecars, sound lifecycle hooks (`"shell": "bash"`), and compressed
`Signals:`-tagged cold references — empirically validated across **three
models at matched `xhigh` effort** (`gemini-4-neon-xhigh`,
`gemini-helium-xhigh`, and local `glimmer-1.5-uncensored` via Claude Code
`2.1.323`). Install the thin [router](skills/proof-driven-engineering/SKILL.md)
standalone or install all **17 orthogonal, auto-discoverable skills**
(`proof-driven-engineering` plus 16 `pde-*` specialists including
`pde-check-skill`) as a suite or multi-host plugin.

[Tiếng Việt](README.vi.md) · [Design and sources](SOURCES.md) · [Validation](VALIDATION.md) · [Evaluation](evals/README.md) · [Benchmarks](benchmarks/README.md)

## How it works

1. **Fused-Turn Plain-Imperative Execution (`T1 → T2 → T3 → T4`):**
   - **`T1` Recon & Silent Pin:** Read targets, callers, and failure signals in
     parallel before editing (`Recon-First, Edit-Once`). Maintain a compact
     silent pin internally (`Goal | Authority | Exclusions | Check`) without
     printing visible contracts, checkpoints, or step-by-step narration unless
     explicitly requested.
   - **`T2` Edit-Once:** Batch coherent, caller-complete edits in minimal turns
     with zero speculative abstractions or explanatory code comments.
   - **`T3` Verify & Falsify:** Run real boundary checks (tests, clippy/linters,
     paired benchmarks, or readback) with bounded output (`<= 4 KB` snippets,
     never dumping raw multi-thousand-line logs into context).
   - **`T4` Crisp Result:** Report observed outcomes cleanly and list every
     unexercised check explicitly as `NOT VERIFIED`.
2. **Deterministic Stdlib Sidecars (`0` Dependencies, Python 3.11+):**
   - [`pde_recon.py`](skills/proof-driven-engineering/scripts/pde_recon.py):
     classifies diff/repo scope and slices cold `references/*.md` on demand
     (`<= 6,144 B`) via `Signals:` tags (`--slice-refs`, skipping `--root` on
     tiny `<4`-file diff-only workspaces).
   - [`pde_audit.py`](skills/proof-driven-engineering/scripts/pde_audit.py):
     deterministic `plan`, `snapshot`, `gate`, and `ledger-check` verifier for
     security diff audits and bug hunts.
   - [`pde_check_skill.py`](skills/proof-driven-engineering/scripts/pde_check_skill.py):
     static security scanner for untrusted third-party skill packages (`10/10`
     in `486.56 ms` at `0` LLM tokens on blinded Lane 4 fixtures).
3. **Sound Lifecycle Hooks (`"shell": "bash"`, Mode `100755`):** Fixes
   `v2.0.0`'s broken `"shell": "sh"` hook declarations (dropped by Claude Code
   `2.1.323` with `22` invalid warnings) to register **5 live hooks** across
   `SessionStart`, `PreCompact`, `PreToolUse`, `PostToolUse`, and
   `PostToolUseFailure` — unlocking organic Turn-1 `Skill` activation even on
   30B local `glimmer-1.5-uncensored`.
4. **Compact Auto-Discoverable Progressive Disclosure:** All **17 skills** stay
   auto-discoverable (`0` `disable-model-invocation: true`, `17/17`
   `allow_implicit_invocation: true`) at **`2,029` `name: description` chars
   (`-24.29%` vs `v2.0.0`'s `2,680`)** and **`2,113` index-block chars
   (`-23.41%` vs `2,759`)**, while cold `references/*.md` shrank **`-50.15%`**
   to `73,388 B`. Restoring auto-discovery in `rc2` fixed `rc1`'s manual-tier
   hub-dispatch drop (`Neon 84.4% → 96.9%`, `Helium 62.5% → 96.9%`).
5. **Authority Ceiling & Untrusted Data Spotlighting:** Separate
   `read < local-verify < edit < operate < publish`. Wrap untrusted logs,
   diffs, notes, or skill packages in
   `<untrusted_data source="..." trust="untrusted">...</untrusted_data>`.

## 17 first-class skills

| Skill | Role | Primary boundary & expected deliverable |
| --- | --- | --- |
| [`proof-driven-engineering`](skills/proof-driven-engineering/SKILL.md) | Router | Fused-turn triage, silent pin, tactical pivot, authority ceiling, and multi-wave orchestration |
| [`pde-research`](skills/pde-research/SKILL.md) | Process | Version-matched facts, dependency/API grounding, counterexamples, and scope limits |
| [`pde-design`](skills/pde-design/SKILL.md) | Process | Competing architectures and contracts assessed under identical constraints |
| [`pde-plan`](skills/pde-plan/SKILL.md) | Process | Ordered execution DAG waves, file ownership, worktrees, handoffs, and compact working pins |
| [`pde-diagnose`](skills/pde-diagnose/SKILL.md) | Process | Defect-infection-failure root-cause trace, instant tactical pivot, and discriminating evidence |
| [`pde-implement`](skills/pde-implement/SKILL.md) | Mutate | Recon-first, edit-once implementation at the causal owner with whole-caller closure |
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
| [`pde-check-skill`](skills/pde-check-skill/SKILL.md) | Supply Chain | Static security audit of untrusted third-party skill packages, hooks, and embedded steering |

## Install & multi-host plugins

Review the [router source](skills/proof-driven-engineering/SKILL.md) before
installing. A skill grants no permissions; core workflows operate without Python.

- **Antigravity:** [`.antigravity-plugin/plugin.json`](.antigravity-plugin/plugin.json),
  or local install into `~/.gemini/config/skills/` / `.agents/skills/`.
- **Codex:** [`.codex-plugin/plugin.json`](.codex-plugin/plugin.json), or local
  install into `~/.agents/skills/` (`$proof-driven-engineering` / `$pde-<skill>`).
- **Claude Code:** [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json),
  [`.claude-plugin/marketplace.json`](.claude-plugin/marketplace.json), and
  [`hooks/hooks.json`](hooks/hooks.json) (`5` live hooks with `"shell": "bash"`),
  or local install into `~/.claude/skills/`.
- **Cursor:** [`.cursor-plugin/plugin.json`](.cursor-plugin/plugin.json) and
  [`hooks/hooks-cursor.json`](hooks/hooks-cursor.json).
- **ChatGPT:** upload the standalone router ZIP or individual `--suite --zip`
  archives built below via [ChatGPT Skills](https://chatgpt.com/skills).

Preview or apply a local installation across Antigravity, Codex, and/or Claude Code:

```sh
python scripts/update_local.py antigravity codex claude
python scripts/update_local.py antigravity codex claude --apply
python scripts/update_local.py antigravity codex claude --suite --apply
```

The [updater](scripts/update_local.py) accepts absent installations or clean
`0.6.0`, `0.7.0`, `1.0.0`, and `2.0.0` layouts; leaves identical installations
untouched; refuses customized contents or symlinks; stages outside discovery;
retains backups; rolls back on mid-swap failure; and verifies per-file SHA-256
readback.

## Build clean distributions

```sh
python scripts/build_skills.py --check --check-plugins
python scripts/build_skills.py .local/chatgpt --zip
python scripts/build_skills.py .local/suite --suite
python scripts/build_skills.py .local/suite-zips --suite --zip
```

`--suite` exports all 17 clean skills with surgical script bundling (all 6
stdlib scripts in the router; domain-relevant scripts only in specialists). No
hook modifies global user instructions; see
[integrations/AGENTS.fragment.md](integrations/AGENTS.fragment.md) for an
optional project snippet.

## Validated results & honest limits (`3.0.0`)

Full tables, raw counts, cross-model blind judges, paired `compare_bench.py`
ratios, Phase 1 `dev` ablation, and `NOT VERIFIED` limits live in
[VALIDATION.md](VALIDATION.md) (preserving `0.1.0`–`2.0.0` history verbatim).

- **Lane 1 (Engineering & AST Mutation, `rc1`):** `#1` AST mutation kill on
  **both** Neon (**`82.55%`**, `194/235`, vs `v2 76.47%`, `karpathy 79.89%`,
  `ponytail 79.41%`, `baseline 74.12%`, `superpowers 73.59%`) and Helium
  (**`83.20%`**, `208/250`, vs `superpowers 79.74%`, `ponytail 79.70%`,
  `v2 79.06%`, `baseline 78.17%`). Idle-Mac 15-round paired ARM64 Rust perf:
  `13/13` harness `--require-perf-win` PASS (Helium `v3` fastest skilled arm
  at `19.083 us`; `baseline` `16.833 us`).
  *Trade-offs:* Neon L1 `cost_std` was `+13.02%` vs `v2` (still `-2.15%` vs
  `baseline`, `-5.92%` vs `ponytail`, `-8.73%` vs `superpowers`, `-10.41%` vs
  `caveman`); Glimmer Lane 1B hit the `1,800 s` `xhigh` wall cap on all 4 arms
  (`v3` `1/6` vs `ponytail` `5/6`).
- **Lane 2 (Sealed OSS CVEs & Blind Judges, `rc1`):** Neon All-9 **`9/9
  (1.000)/0/0/0`**, beating `cloudflare_sec_audit` on both quality (`9/9` vs
  `8/9`) and cost (**`-36.41%`**, `SIG_IMP`), `codex_security` (**`-25.38%`**,
  `SIG_IMP`), and `v2` (`-3.17%` All-9 / `-12.31%` Core-4). Helium Core-4
  cleared `v2`'s `fixR` (`0.25 → 0.00`) and halved `gFP` (`-36.31%` vs
  `cloudflare`, `-8.59%` vs `codex`). Glimmer 2-CVE completed **`2/2` clean**
  (`R=1.0/0/0/0`, `Skill` ×2 each, `0` hook warnings) while `baseline` hit
  `2/2 TO` and `cloudflare` hit `1/2 TO`. Blind judges: Neon All-9 `24.72/25`,
  Helium Core-4 `14.75/15` (unrescaled `0..3` scale), Glimmer `24.38/25`.
- **Lane 3 (`fp_bughunt`) & Lane 4 (`check_skills_suite`):** `100%` on all 3
  models; Lane 3 Neon `-27.73%` vs `claude_bughunter` (overhead vs `baseline`/`v2`
  on tied task); Lane 4 CLI `pde_check_skill.py` **`10/10` in `486.56 ms` at
  `0` tokens**, agent arm `-49.98%` vs `baseline` / `-40.52%` vs `codex` on
  Neon and `-26.57%` vs `codex` on Helium.
- **Lane 5 (Live Uncoached Routing — `v2` vs `rc1` vs `rc2`):** Removing
  `disable-model-invocation: true` in `rc2` (`2,029` chars, `-24.29%` vs `v2`)
  recovered **`31/32 (96.9%)`** on Neon (`-34.07%` vs `rc1`, `-6.86%` vs `v2`,
  `7/7` neg zero-load), **`31/32 (96.9%)`** on Helium (`-6.42%` vs `rc1`,
  `-0.57%` vs `v2`, `7/7` neg zero-load), and **`8/8 (100.0%)`** on Glimmer
  1.5 (`-10.54%` `cost_std` / `-16.53%` GPU vs `rc1`, `pde-migrate` recovered,
  `3/3` neg zero-load, `0` invalid hook warnings).

## Validate a checkout

```sh
python -m pip install -r requirements-dev.txt
python -B -m unittest discover -s tests -v
python -B -m unittest discover -s evals/fixtures/catalog -v
python -B -m unittest discover -s evals/fixtures/systems_kernel -v
python -B -m unittest discover -s evals/fixtures/service_api -v
python -B -m unittest discover -s evals/fixtures/sqlite_migration -v
python -B -m unittest discover -s evals/fixtures/ambiguous_spec_service -v
python -B -m unittest discover -s evals/fixtures/rollback_minefield_refactor -v
python -B -m unittest discover -s evals/fixtures/noisy_ci_compaction_debug -v
python -B -m unittest discover -s evals/fixtures/cache_consistency_refactor -v
python -B -m unittest discover -s evals/fixtures/concurrent_deadlock_fix -v
python -B -m unittest discover -s evals/fixtures/contract_evolution_migration -v
python -B -m unittest discover -s evals/fixtures/wire_protocol_parser -v
python -B benchmarks/harness.py --selftest
python -B benchmarks/harness.py --validate-routing --json
python -B scripts/build_skills.py --check --check-plugins
git diff --check
```

When Rust is installed, also run `cargo clippy --all-targets -- -D warnings` and
`cargo test --release` inside `evals/fixtures/rust_systems`, and pass
`--require-rust` to `benchmarks/harness.py --selftest` (`101/101`).
[Contributing](CONTRIBUTING.md) · [License](LICENSE) · [Security](SECURITY.md)
