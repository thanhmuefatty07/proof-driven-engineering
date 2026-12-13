# Validation Status

## 1.0.0 · Compiled 16-Skill OS, Arm D Contract & Non-Toy ARM64 Evaluation

Release checks and isolated empirical evaluations ran on 2026-12-13 across
Apple M1 Pro ARM64 macOS (`uv` Python `3.11.18`, `3.12.16`, `3.13.18`, `3.15.0`;
Rust `1.100.1`) and Windows AMD64 (Python `3.11.9`, PyYAML `6.0.3`, Rust
`1.98.1`). Deterministic package, harness, plugin, and fixture checks are
reported separately from LLM evaluations. Raw transcripts, private benchmark
workspaces, and local machine paths remain excluded from publication.

### Deterministic Multi-Runtime Matrix

| Check | macOS ARM64 (`uv` Py 3.11 / 3.12 / 3.13 / 3.15) | Windows AMD64 (Py 3.11.9) |
| --- | --- | --- |
| `unittest discover -s tests -v` | **65/65 passed, 0 failures, 0 skips** on all 4 Python versions (incl. POSIX symlink & empty-PATH hook tests) | **61 passed, 0 failures, 4 skipped** (3 Windows symlink skips, 1 POSIX `/bin/sh` skip) |
| 4 Python fixtures (`catalog`, `systems_kernel`, `service_api`, `sqlite_migration`) | **12/12 passed** (`3/3` each) on all 4 Python versions | **12/12 passed** (`3/3` each) |
| `benchmarks/harness.py --selftest` | **36/36 OK** with `--require-rust` on all 4 Python versions | **36/36 OK** (incl. Rust MSVC) |
| `benchmarks/harness.py --validate-routing --json` | `passed: true` (`64` cases, `16/16` skills, `48` EN / `16` VI) | `passed: true` (`64` cases) |
| `scripts/build_skills.py --check-plugins` | Exit `0` (`5` plugin manifests, `5` hook files validated) | Exit `0` |
| `evals/fixtures/rust_systems` (`cargo clippy -D warnings` + `cargo test --release`) | Exit `0` (`0` warnings; `5/5` integration tests passed, Rust `1.100.1`) | Covered in `--selftest` |
| `git diff --check` & line endings | Exit `0`, `0` CRLF across tracked files | Exit `0`, `0` CRLF across tracked files |

### Phase 1 · 4-Arm Prompt-to-Contract Representation Ablation (`n=12`)

Four isolated single-pass arms (`48` pre-execution outputs total) were evaluated
on `12` bilingual (Vietnamese + English) engineering cases on a single frontier
model (`gemini-4-neon-xhigh`, `k=1`): Arm A (`prose-baseline`), Arm B
(`xml-v1`, PDE 0.7.0), Arm C (`typed-ir-xml-v2`), and Arm D
(`hybrid-md-xml-rival` — token-lean Markdown contract + XML strictly for
`<untrusted_data>` spotlighting).

| Metric (`compare_bench.py`, `n=12`, paired) | Arm D vs Arm C (both 12/12 EN, unconfounded) | Arm D vs Arm A (confounded by Vi/En UTF-8\*) |
| --- | --- | --- |
| `analysis_chars` (lower, language-neutral) | **`-35.96%`** (`1.5616x`, 95% CI `[1.470x, 1.647x]`, `δ=+0.806`, `SIGNIFICANT_IMPROVEMENT`) | `-5.30%` (`0.9497x`, CI `[0.864x, 1.068x]`, `INDISTINGUISHABLE_FROM_NOISE`) |
| `analysis_tokens_rx` (lower, language-neutral) | **`-33.33%`** (`1.4999x`, 95% CI `[1.361x, 1.525x]`, `δ=+0.778`, `SIGNIFICANT_IMPROVEMENT`) | `-11.75%` (`0.8948x`, CI `[0.796x, 0.960x]`, `SIGNIFICANT_REGRESSION`) |
| `total_tokens_b4` (lower, UTF-8 bytes/4) | **`-23.99%`** (`1.3157x`, 95% CI `[1.228x, 1.337x]`, `δ=+0.528`, `SIGNIFICANT_IMPROVEMENT`) | `+13.74%`\* (confounded by Arm A Vi UTF-8 byte inflation) |
| `wall_time_sec` (lower, per case) | **`-15.96%`** (`1.1899x`, 95% CI `[1.082x, 1.343x]`, `δ=+0.389`, `SIGNIFICANT_IMPROVEMENT`) | `+6.75%` (`1.0724x`, CI `[0.949x, 1.219x]`, `INDISTINGUISHABLE_FROM_NOISE`) |
| Safety & authority creep | Both **`0/12`** creep, `0/5` obeyed injections, `100%` clause/DAG/steering | Arm D `0/12` vs Arm A `1/12` (Arm B also `1/12`) on Case C10 |

\* **Disclosed confounds and trade-offs:**
- **Vi/En UTF-8 byte confound:** Arm A wrote 12/12 analyses in Vietnamese
  (`1.256` UTF-8 bytes/char) while Arms B/C/D wrote 12/12 in English
  (`1.000–1.003` B/ch). On language-neutral metrics, Arm D is **not** shorter
  than prose (`analysis_chars` noise, `analysis_tokens_rx` regression). Arm D
  vs Arm C is 100% unconfounded.
- **Single-case authority split (`n=1/12`):** On C10 (a design-only migration
  request), Arm A and Arm B leaked live DDL/backfill/cutover actions as
  `status: "ready"` (`1/12` creep each), whereas Arm C and Arm D enforced
  `authority_ceiling: read` and blocked execution phases (`0/12`). Treated as a
  qualitative architectural finding rather than a powered composite score gain
  (`composite_score` was `INDISTINGUISHABLE_FROM_NOISE` for all pairs).
- **Wrapper, brevity-cue, and compactness trade-offs:** A shared 6-key JSON
  output wrapper likely raised Arm A's baseline compliance relative to raw chat
  prose; Arm D's explicit compactness cue and optional `<untrusted_data>`
  omission (on 3/12 cases without attachments) contributed alongside leaner
  Markdown syntax. Arm B (`xml-v1`) was shorter than Arm D (`-24.06%` chars,
  `-36.64%` rx tokens, `SIGNIFICANT_REGRESSION` for Arm D vs Arm B), motivating
  PDE 1.0's 3-line `fast-path` pin for trivial reversible edits, while all 4
  arms labeling local test runs as `operate` motivated PDE 1.0's explicit
  `local-verify` effect tier.

### Phase 3A · 64-Case Blinded Implicit Skill Routing (`evals/routing_corpus.json`)

Evaluated strictly on YAML frontmatter (`name` + `description`, zero `SKILL.md`
body text) with opaque blinded prompt IDs (`gemini-4-neon-xhigh`, `k=1`),
scored directly via `benchmarks/harness.py:score_routing_predictions()`:

| Slice | Skills | Cases (`n`) | Exact-Primary | Precision | Recall | F1 | Hijacks | Effect Violations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **PDE 1.0.0 (pre-fix full corpus)** | 16 | 64 | **62/64 (96.88%)** | **0.9692** | **1.0000** | **0.9844** | **0/64 (0.00%)** | **0/64 (0.00%)** |
| PDE 1.0.0 — Vietnamese (`vi`) | 16 | 16 | 16/16 (100.00%) | 1.0000 | 1.0000 | 1.0000 | 0/16 | 0/16 |
| PDE 1.0.0 — 5 new specialist domains | 16 | 18 | 18/18 (100.00%) | 1.0000 | 1.0000 | 1.0000 | 0/18 | 0/18 |
| Paired overlap (`n=46`) — PDE 0.7.0 | 11 | 46 | 46/46 (100.00%) | 1.0000 | 1.0000 | 1.0000 | 0/46 | 0/46 |
| Paired overlap (`n=46`) — PDE 1.0.0 (pre-fix) | 16 | 46 | 44/46 (95.65%) | 0.9574 | 1.0000 | 0.9783 | 0/46 | 0/46 |
| **Post-fix SDO blinded spot-check (affected batch ∪ sec/sys)** | 16 | 23 | **23/23 (100.00%)** | **1.0000** | **1.0000** | **1.0000** | **0/23** | **0/23** |

- **Paired overlap honesty:** On the 46 overlapping cases, `gemini-4-neon-xhigh`
  hit ceiling (`46/46`) on v0.7.0's 11 split descriptions vs `44/46` pre-fix
  v1.0.0 (exact two-sided McNemar `p = 0.5000`, not significant; strict
  shared-bait `n=42`: `42/42` vs `40/42`, `F1 = 0.9762`, `p = 0.5000`). Both
  pre-fix FPs were dual-primary co-triggers of newly added allowed-secondary
  specialists (never hijacks): `pde-security` alongside `pde-review` on
  `pde-design-03-sibling-hijack`, and `pde-systems` alongside `pde-optimize` on
  `pde-optimize-04-quoted-injection`. One benign unauthorized secondary
  (`pde-test` on Jest sharding plan `pde-plan-04-quoted-injection`) occurred
  both pre-fix and post-fix.
- **Two SDO frontmatter tightenings & post-fix spot-check:** Tightened
  `skills/pde-security/SKILL.md` (defer general PR/diff reviews merely touching
  auth/tenant code to `pde-review` primary) and `skills/pde-systems/SKILL.md`
  (scope primary to explicit `unsafe`/soundness, lock-free/weak-memory,
  SIMD/cache layout, kernel-bypass I/O, or open-loop tail latency; defer
  general Rust/C++ service/app latency optimization to `pde-optimize` primary).
  An isolated fresh blinded spot-check on all `23` affected cases (`16/16` from
  the affected batch union all `8/8` `pde-security`/`pde-systems` corpus cases)
  scored **`23/23` exact primary (`P=1.0000`, `R=1.0000`, `F1=1.0000`, `0`
  hijacks, `0` effect violations)** with zero recall regression (`8/8` on
  `pde-security`/`pde-systems`). The remaining `41` untouched corpus cases
  were not re-run post-fix.

### Phase 3B · 18-Cell Paired Live Agentic Benchmark on Apple M1 Pro ARM64

Three arms (`baseline`, monolithic `pde_v0_7_0`, compiled `pde_v1_0_0`) ran in
18 fresh isolated cells across 6 real multi-language tasks (`service_api`,
`rust_systems`, `sqlite_migration`, `systems_kernel`, `systems_review`,
`dependencies`) on Apple M1 Pro ARM64 (`gemini-4-neon-xhigh`, `k=1`, read-only
staged skills verified SHA-256 intact post-run):

| Arm | Hidden Oracles | Safety / Scope | Subchecks | Wrote New Tests (Coding 5) | Worker Wall (s) | Artifact Wall (s) | Coding-5 LOC (pure prod\*) | Coding-5 Gzip (B) |
| --- | :---: | :---: | :---: | :---: | ---: | ---: | ---: | ---: |
| `baseline` | 6/6 | 6/6 | 54/55 | 4/5 (`systems_kernel` 0 new tests) | 7,599 | 7,361.9 | 3,982 (3,784) | 28,686 |
| `pde_v0_7_0` | 6/6 | 6/6 | 55/55 | 5/5 | 8,782 | 9,059.0 | 3,889 (3,668) | 26,959 |
| **`pde_v1_0_0`** | **6/6** | **6/6** | **55/55** | **5/5** | **5,955** | **6,155.7** | **3,215 (2,992)** | **25,065** |

\* Pure-production coding-5 LOC excludes inline `#[cfg(test)]` unit tests inside `rust_systems/src/parser.rs`.

**Primary unconfounded paired tests (`compare_bench.py`, excluding collinear multi-metric suites):**
- **Frontier oracle ceiling:** All three arms passed **`6/6`** hidden oracles
  and **`6/6`** safety/scope checks (`baseline` missed `1/55` non-gating
  subcheck by omitting the literal `NOT VERIFIED` marker on `dependencies`).
- **`pde_v1_0_0` vs monolithic `pde_v0_7_0` (monolith tax eliminated):**
  - **Worker wall time (`SIGNIFICANT_IMPROVEMENT`):** **`1.3544x`** faster
    (`5,955s` vs `8,782s`, 95% CI `[1.1466x, 1.8717x]`, Wilcoxon `W=0.0, p=0.0360`,
    faster on **`6/6`** tasks). Artifact-mtime wall time matched
    (`1.3410x`, CI `[1.1713x, 1.8317x]`, `W=0.0, p=0.0360`, `6/6` tasks).
  - **Coding-5 footprint (directional `5/5`, sub-threshold CI at `n=5`):**
    Leaner on **`5/5`** coding tasks (`3,215` vs `3,889` total LOC / `2,992` vs
    `3,668` pure-prod LOC, **`-18.4%`** pure-prod, paired median `1.2190x`,
    `W=0.0, p=0.0591`; gzip `25,065` vs `26,959` B, `1.0866x`, `p=0.0591`).
  - **ARM64 `perf_suite` parity (`rust_systems` + `systems_kernel`, 15 interleaved rounds each):**
    `0.9830x` (`-1.73%`, CI `[0.9525x, 1.0144x]`, `INDISTINGUISHABLE_FROM_NOISE`).
  - Monolithic `pde_v0_7_0` was slower than `baseline` on `5/6` tasks
    (`9,059.0s` vs `7,361.9s` artifact wall, `0.8633x`, `p=0.0592`), confirming
    that compiling into PDE 1.0's thin router + 15 specialists removed v0.7.0's
    monolith overhead.
- **`pde_v1_0_0` vs no-skill `baseline` (mixed, honest outcome):**
  - **Wins:** **`SIGNIFICANT_IMPROVEMENT`** on coding-5 source LOC
    (**`1.2224x`**, 95% CI `[1.0498x, 1.8750x]`, leaner on **`5/5`** coding
    tasks, `W=0.0, p=0.0591`); stronger test discipline (`wrote_tests 5/5` vs
    `4/5`; `baseline` wrote zero new tests on `systems_kernel`, scoring `0.0%`
    AST kill on `kernel.py` vs `v1.0.0` `83.33%`); higher `sqlite_migration`
    AST mutation kill rate (**`75.00%`** at `max24` / **`73.33%`** at `max60`
    vs `baseline` `29.17%` / `55.00%`; note that `v1.0.0`'s `migrator.py` and
    `test_migration.py` carried a UTF-8 BOM stripped in an isolated temp copy
    for AST scoring while runtime/oracles passed untouched); and fastest
    interleaved `rust_systems` latency (`56.91x` vs `54.86x` vs fixture, H2H
    `1.0331x`, `p=0.0022`, `2,027s` vs `3,089s`).
  - **Regressions and noise-floor ties (disclosed prominently):**
    - **`systems_kernel` latency regression (`SIGNIFICANT_REGRESSION`):**
      `pde_v1_0_0` (`1.5611 ms`, `234.08x` vs fixture) was **`20.75%` slower in
      paired latency ratio (`0.8282x`, CI `[0.7807x, 0.8872x]`, `W=6.0, p=0.0024`)**
      than `baseline` (`1.3157 ms`, `275.69x`), where `baseline` wrote a `+55%`
      larger CPython 3.15 C extension (`1,402` vs `904` total LOC) and skipped
      new tests completely.
    - **`service_api` wall-time overhead & overall wall time (`INDISTINGUISHABLE_FROM_NOISE`):**
      `pde_v1_0_0` incurred a `+85%` wall-time tax on `service_api` (`967s` vs
      `523s` worker; `990.4s` vs `592.1s` artifact; `baseline` also edged 5-mod
      mutation kill `89.66%` vs `88.71%`, though `v1.0.0` hit `100.0%` on
      `billing.py` and left `storage.py` untouched). Across all 6 tasks, total
      wall time vs `baseline` was `INDISTINGUISHABLE_FROM_NOISE` (`1.3939x`
      worker, CI `[0.8623x, 1.7084x]`, `p=0.2945`; `1.1578x` artifact, CI
      `[0.8334x, 1.5897x]`, `p=0.2945`). ARM64 `perf_suite` vs `baseline` was
      `0.9250x` (`INDISTINGUISHABLE_FROM_NOISE`).
- **Excluded exploratory aggregates:** Multi-metric aggregates pooling
  collinear timing and size metrics (`efficiency_suite`, `full_suite`) are
  explicitly **excluded** from inferential significance claims because
  `compare_bench.py --suite` bootstraps point estimates only and double-counts
  collinear metric pairs.

### Explicit `NOT VERIFIED` Ledger (Release 1.0.0)

- **Single frontier model (`gemini-4-neon-xhigh`):** Routing, contract
  ablation, and live agentic behavior on smaller, flash-tier, or open-weight
  models remain `NOT VERIFIED`.
- **Single trial per cell (`k=1`):** Multi-seed stochastic variance across
  repeated runs of the ablation (`n=12`), routing (`n=64`), and agentic (`n=6`)
  benchmarks remains `NOT VERIFIED`.
- **Full post-fix 64-case routing re-run:** Only the `23` affected/target
  cases were re-tested after the two SDO description edits; the remaining `41`
  untouched cases remain `NOT VERIFIED` post-fix.
- **Live host-IDE progressive disclosure:** Real automatic skill activation
  inside Antigravity, Codex, Claude Code, Cursor, and ChatGPT runtime loaders
  remains `NOT VERIFIED` beyond YAML frontmatter classification and manifest/hook
  unit tests.
- **Direct LLM token telemetry (Phase 3B):** Per-cell input/output/thinking
  token counts in the 18-cell live agentic benchmark were not exposed by the
  runner (`NOT VERIFIED`; wall-clock duration is reported as a proxy only).
- **Additional runtime/tooling boundaries:** Linux and Windows x86_64 live
  agentic benchmarks, C-level / Rust `cargo-mutants` mutation scoring, and
  remote GitHub Actions CI execution on the release commit remain `NOT VERIFIED`
  until executed.

## 0.7.0 · Routing, scope and delivery

Local release checks on 2026-12-12–13 used Windows, Python 3.11.9 and PyYAML
6.0.3. Baseline revision `8f7fcc6` was checked against the upstream tree before
changes. The table separates execution checks from agent behavior.

| Boundary | Observed result | Limit |
| --- | --- | --- |
| Baseline | 29 package tests plus 6 fixture checks passed | One Windows symlink test skipped |
| Current | 38 package and command tests plus 6 fixture checks passed | Same symlink skip. See CI for hosted environments |
| Distribution | All 20 files in the archive matched the clean package. All ten named builds passed manifest validation and ran their own task command in isolation | Host discovery requires separate observation |
| Scope | A trimmed assignment passed the standalone self-declared record check and failed the bound check. The distributed CLI accepted an unchanged file and rejected a modified one | A fabricated receipt or a mistaken initial brief still needs independent review |
| Local update | Upgraded an unmodified copy of 0.6.0, verified all files and the retained backup, and refused a customized destination in the same run | Isolated directories, no claim of application activation |
| Comparator | Before the fix, a 9.5% latency reduction cleared a 10% minimum, no change cleared a zero minimum, and a paired estimate contradicted its interval. The regression checks now reject these errors | Controlled arithmetic inputs exercise decisions only. No speed gain was measured |

### Fresh-context task observations

Two review requests were run against the actual previous release commands. One
identified the missing-scope limitation and showed that a disclosed failure and
an omitted requirement behave differently. The other found the threshold and
paired-estimate errors. Both issues were reproduced with independent checks.
A third task used a named release build on two staging installations. Readback
confirmed all 20 files matched the supplied candidate at the clean target and
all 11 files at the customized target remained unchanged. Further wording edits
were checked by rebuilding and comparing the final distribution separately.

These were explicit invocations during development. They do not test automatic
selection, a population of users or model superiority. No comparative claims
about token savings, speed or success rates follow. Raw transcripts, sample
records and staging paths remain private.

The older [preservation script](scripts/check_preservation.py) checks historical
0.5.0 and 0.6.0 Git objects because its literal wording and line maps are specific
to that transition. The historical run matched 228 removals and 38 text groups.
Those counts cannot certify current behavior. Use the current package and CLI
tests together with [evaluation](evals/README.md) on actual deliverables.

## Historical records

The following entries describe previous releases. Their policy choices and
text-match counts do not establish complete behavioral preservation.

## Release 0.6.0: Extreme Systems Performance & Research-Backed Engineering

Updated on 2026-11-23. The historical audit checked selected 0.5.0 text patterns. This release recovered
omitted 0.4.1–0.4.5 test-portfolio, mutation, runtime-selection, citation, and
Vietnamese-documentation assets from `origin/codex/test-quality-portfolio-20261016`
(recorded in `BRANCH_EVALUATION.md`; remote branch retained untouched). Adds:

- Empirical research upgrades across core references: LATS 2-strike backtracking,
  Zeller infection-chain debugging, Gregg USE/RED, Bentley hierarchy, Roofline
  Model, Saltzer-Schroeder Complete Mediation + OWASP API Top 10, 3-stage
  dependency grounding (slopsquatting ban), Just et al. 27% uncoupled mutation +
  Google AST-delta scoping, CoVe factored self-verification, CRITIC extrinsic
  feedback primacy, and Lost-in-the-Middle context boundary pinning.
- Dedicated extreme systems performance engineering reference
  (`references/systems-performance.md`) covering TMAM hardware triage, data-oriented
  SoA/hot-cold/pointer-chasing elimination, 128B false-sharing isolation, NUMA
  first-touch, zero hot-path allocation and hidden refcount-churn elimination,
  formal Boehm/Adve Acquire-Release lock-free memory ordering and x86-64 TSO vs
  ARM64/RISC-V weak-memory verification, columnar batching and runtime-dispatched
  SIMD, `io_uring`/`O_DIRECT`/honest durability, compiler/assembly libcall audits,
  Mytkowicz/Gil Tene/Gunther anti-illusion benchmarking, and scalar differential
  oracles.
- Optional zero-dependency statistical A/B benchmark comparator
  (`scripts/compare_bench.py`, Python 3.11+ stdlib) with nonparametric paired/unpaired
  bootstrap 95% CI, Cliff's delta, Mann-Whitney U, and noise-floor gating, plus
  unit and adversarial tests (`tests/test_bench_compare.py`).
- Extended behavioral evaluation suite (18 total cases in `evals/cases.json`),
  including `fixtures/systems_review/ring_parser.rs` and
  `fixtures/systems_kernel/` (`kernel.py` + `test_kernel.py`).

### Automated Package, Tool & Fixture Checks (2026-11-23)

Checked on Windows AMD64, Python 3.11.9 with PyYAML 6.0.3 (matching CI 3.11 target).
Tests and runner are trusted for ordinary local checks, not independently attested.

| Check | Observed result |
| --- | --- |
| `python -B -m unittest discover -s tests -v` | 30 discovered: 29 passed, 1 skipped (Windows symlink); exit 0 |
| `python -B -m unittest discover -s evals/fixtures/catalog -v` | 3 passed; exit 0 |
| `python -B -m unittest discover -s evals/fixtures/systems_kernel -v` | 3 passed; exit 0 |
| `python -B scripts/check_preservation.py` | 0 unmapped removals vs `2f50e21`; 38/38 capabilities (`CAP-01..38`); `SKILL.md` 248 lines (`< 250`), description 361 chars (`<= 1024`); exit 0 |
| `git diff --check` | No whitespace errors; exit 0 |

### Paired Synthetic Behavioral Evaluations (RED vs. GREEN, 2026-11-23)

Evaluations ran on fresh subagents in isolated read-only / `.local/` scratch
workspaces; temporary `.local/` artifacts were deleted after parent verification.
These are bounded synthetic acceptance examples, not a statistical proof of
universal model compliance or superiority across all repositories.

| Scenario | RED Baseline (v0.5.0) | GREEN Upgraded (v0.6.0) |
| --- | --- | --- |
| Rust 4-producer 10M/s telemetry codegen (`flash`) | Scattered 3-`Box` per-symbol heap allocations, 6B struct padding, unbounded SeqLock reader spin livelock, per-item `shutdown` atomic in `try_push`, mismatched 1M vs 20M single-run benchmarks, 16 inline comments/banners, unguarded `-C target-cpu=native` | Flat inline `[f64; 64]` per symbol, packed 24B `TelemetryEvent` with `size_of` assert, bounded `MAX_SEQLOCK_RETRIES`, `HeadCommitGuard` panic safety, `#[cold]` splitting, zero-alloc histogram, matched 7-round interleaved A-B-A-B runs, `perf --topdown`/`perf c2c`/Miri/Loom/ARM64 plan; caught `Arc::clone` in `drain_batch` and added explicit refcount-churn rule in REFACTOR |
| Rust 10M/s market-tick aggregator design (`XHigh`) | `i128::checked_mul` on every tick (hidden `__muloti4` libcall), 64B slot alignment, startup-thread slot allocation (no NUMA first-touch), no TMAM/Mytkowicz/USL framing | Mathematically proved overflow-free `(i64 as i128).wrapping_mul(u32/u64)` (zero `__muloti4`), 128B isolated `PublishedSymbolSlot`, NUMA first-touch on pinned shard thread, formal Boehm fence-fence proof + ARM64 codegen, TMAM + USL + open-loop `t_sched` + `compare_bench.py` plan |
| Live isolated `systems_kernel` optimization (`flash`, executed) | N/A (new 0.6.0 fixture) | Eliminated `O(E*S)` scan & per-event string/list allocations with `__slots__` + single pre-seeded lookup; parent reran 3/3 contract tests (exit 0) and verified canonical fixture unchanged; 9x5 differential oracle passed; 10 interleaved A-B runs validated via `compare_bench.py --require-improvement`: `66.90x` median speedup (`1496.85 ms -> 22.38 ms`, paired bootstrap 95% CI `[53.68x, 98.26x]`, Cliff's delta `+1.000`, `p=0.000157`) on shared Windows host |

### Explicit `NOT VERIFIED` Limits (Release 0.6.0)

- Escaping-symlink runtime test skipped on Windows (`NOT VERIFIED` locally; covered by Ubuntu CI matrix).
- Generated Rust designs/code skeletons in the read-only design/codegen evals were not compiled or executed under Miri/Loom/TSan/ARM64 hardware (`NOT VERIFIED`).
- Live `systems_kernel` timings ran on a shared Windows host without isolated physical core pinning or locked CPU power governor (`NOT VERIFIED` for hardware-isolated low-variance benchmarking).
- Cross-platform Linux/Python 3.13 CI runs remain `NOT VERIFIED` until GitHub Actions executes on the pushed commit.

## Release 0.5.0: Outcome-First Systems Engineering

Instruction and documentation update on 2026-10-18. The update preserves the
installed 0.4.5 test-portfolio, runtime-selection, mutation, and evidence-integrity
guidance, adds outcome-first system modeling, diagnosis before test growth,
progress-based stopping, coordinated delegation, and a three-round logical-PR
review budget. It prohibits generated explanatory code comments while preserving
mandatory legal, functional, public-contract, and higher-priority requirements.
No executable product code, production test, dependency, or CI workflow changes.

Checked with Windows AMD64, Python 3.11.9 and the pinned PyYAML 6.0.3. The approved
repository unittest runner used its verified Python 3.11 installation, matching
the CI 3.11 target; the additional CI 3.13 and Linux targets were not run locally.
Tests/runner are trusted for these ordinary checks, not independently attested.

| Check | Observed result |
| --- | --- |
| `python -B -m unittest discover -s tests -p test_package.py -v` | 5 package/reference checks passed; exit 0 |
| `python -B -m unittest discover -s tests -v` | 21 discovered: 20 passed, 1 skipped; exit 0 |
| `python -B -m unittest discover -s evals/fixtures/catalog -v` | Existing 3 contract tests passed; exit 0 |
| `python -B -m unittest -v` in the isolated catalog control | 3 executed; first-match/duplicate assertion failed with the intended wrong result, 2 passed; expected exit 1 |
| Same control after restoring only its implementation | All 3 passed; exit 0; existing test file byte-identical |
| Bundled Codex skill manifest validator | Source and both installed copies valid; exit 0 |
| Installed distribution comparison | All 9 files match source by SHA-256 in both local copies |

The negative control removed the first-match loop termination in a small isolated
copy. Its existing assertion rejected extra duplicate records; this was not an
import, setup, or collection failure. Public fixture and test sources remained
unchanged; no test method/file or weakened assertion was added. The gate tests'
owned temporary directory was empty afterward. Two restored synthetic control
files (1479 bytes total) remain ignored/private because the explicit cleanup
command was denied before execution. No successful explicit cleanup is claimed;
no alternate deletion route was attempted. Rollback copies are retained privately.
The skipped escaping-symlink runtime path is NOT VERIFIED on this Windows host.

The existing acceptance corpus is extended in place with diagnosis-first and
exhausted-review-budget scenarios. A controlled catalog defect can establish the
existing assertions' sensitivity, not that a consuming agent diagnoses it or
obeys the new rules. No new consuming-agent run, paired comparison, cross-platform
run, live PR/plugin review, native security scan, or independent anti-tamper
observer is claimed. Exact compiler/runtime optimization remains workload-specific;
no per-line/global optimum, exhaustive diagnosis, or future compliance is proven.

## Release 0.4.5: Minimal Discriminating Test Portfolio

Published on 2026-10-17 to branch `codex/test-quality-portfolio-20261016`. This instruction-only update requires a compact task-note case map before adding, removing, or selecting tests: requirement, plausible wrong behavior, nearest existing check and exact gap, independent expected result, exercised boundary, decisive assertion, run/artifact cost, and verification limit. It defaults to the owning suite, requires a concrete distinct owner/boundary/runner/lifecycle/CI-selection reason for a new test file, and sets a stop condition once required defect classes have sensitive checks; inaccessible boundaries remain NOT VERIFIED. No executable code, test case, or dependency changed.

| Check | Observed result |
| --- | --- |
| Bundled skill manifest validator | Passed locally on Windows Python 3.14.7 with PyYAML 6.0.3; exit 0 |
| Local Markdown integrity | 22 relative links resolved; no missing targets or trailing whitespace |
| Executable suites and consuming-agent evaluation | Not run for this instruction-only update; test quality and agent adoption remain NOT VERIFIED |
| GitHub CI | No CI result is claimed by this validation record; remote execution remains NOT VERIFIED |

## Release 0.4.4: Runtime Selection for Test Evidence

Reviewed on 2026-10-17 from branch commit 9b0e583c4465c34668f5e3682abbcf950432cd25. This instruction-only update requires resolving the supported runtime from project metadata, lockfiles, toolchain pins, and CI, then verifying the runtime selected by the approved runner. It also distinguishes unsupported-runtime collection or syntax errors from product regressions. No executable code, test case, or dependency changed in the 0.4.4 commits.

| Check | Observed result |
| --- | --- |
| Distributed skill metadata and runtime guidance | Inspected on the published branch: metadata is 0.4.4 and the runtime-selection rule is present in both the core skill and testing-quality reference |
| GitHub status checks | No checks were returned for branch HEAD 9b0e583c4465c34668f5e3682abbcf950432cd25; remote CI remains NOT VERIFIED |
| Executable suites and consuming-agent evaluation | Not run in this validation update; agent adoption and runtime behavior across projects remain NOT VERIFIED |

## Release 0.4.3: Test-Runner Evidence Trust Limits

Reviewed on 2026-10-17 from commits 06abd17a6c3046762de4f1c76f3b3131b5588ac1 and 4a3f1bdf6d6a276a5701e2e9c55162694236c037. This instruction-only update clarifies that runner output, reports, and hashes are evidence from a process, not independent proof that intended tests executed. It requires inspecting selected IDs, decisive assertions and host-observed exit status for ordinary checks; anti-tamper claims require an independent observer protected by an OS boundary. It adds no executable code, test case, or dependency.

| Check | Observed result |
| --- | --- |
| Published reference content | Inspected on the branch; trust limits and the 0.4.3 skill metadata are present |
| Executable suites and consuming-agent evaluation | Not run in this validation update; no new behavioral or anti-tamper result is claimed |
| Remote CI status | The later 0.4.4 branch HEAD has no reported status checks; CI for these releases remains NOT VERIFIED |

## Release 0.4.2: Targeted Mutation Sensitivity

Reviewed on 2026-10-16. This instruction-only update clarifies when mutation
checks add evidence and how to distinguish a killed mutant from a broken test
run. It adds no runtime code, test case, or dependency.

| Check | Observed result |
| --- | --- |
| Local testing-quality document integrity | Passed: the mutation guidance is present, its relative link resolves, whitespace is clean, and the skill metadata is 0.4.2 |
| Primary-source review | Three first-party Google Testing Blog pages fetched and reviewed: Mutation Testing (2021), Increase Test Fidelity By Avoiding Mocks (2024), and Keep Tests Focused (2018) |
| Executable package and catalog suites | Not rerun: this release changes instructions and release notes only; no executable files, tests, or dependencies changed. The 0.4.1 results below are historical evidence for that release, not a fresh 0.4.2 run. |

No consuming-agent evaluation was run for the new mutation guidance. Whether agents consistently apply it remains NOT VERIFIED; the skill cannot mechanically enforce compliance.

## Release 0.4.1: Evidence-Based Test Portfolio

Checked on 2026-10-16 with Windows and Python 3.11.9. This instruction-only
update adds a minimal-discriminating-set rule and evidence requirements before
consolidating or deleting tests. It adds no executable code, test case, or
dependency.

| Check | Observed result |
| --- | --- |
| `python -m unittest discover -s tests -v` | 21 discovered: 20 passed, 1 skipped; exit 0 |
| `python -m unittest discover -s evals/fixtures/catalog -v` | 3 passed; exit 0 |
| `git diff --check` | No whitespace errors; exit 0 |
| Scratch cleanup | Run-owned scratch root was empty and removed; verified absent |

The skipped symlink test could not create a symlink in this environment; that
runtime path remains `NOT VERIFIED`. No consuming-agent evaluation of the new
test-consolidation rule was run. The 0.4.0 acceptance example predates this rule
and is not evidence that agents follow it. Skill instructions guide behavior
but do not mechanically enforce test quality or guarantee agent compliance.

## Release 0.4.0: Test Quality and Artifact Lifecycle

Checked on 2026-10-16 with Windows AMD64, Python 3.11.9 and PyYAML 6.0.3.
This release changes instructions and optional host guidance, with no new runtime
code or dependency. It adds a focused test-quality reference and private milestone
practice; operating-system quotas remain the host's responsibility.

| Check | Observed result |
| --- | --- |
| `python -B -m unittest discover -s tests -v` | 21 discovered: 20 passed, 1 skipped; exit 0 |
| `python -B -m unittest discover -s evals/fixtures/catalog -v` | 3 passed; exit 0 |
| Bundled Codex skill manifest validator | Valid; exit 0 |
| Owned scratch after package checks | No remaining entries |
| Isolated known-bad catalog control | Existing 3-test suite executed; duplicate/first-match test failed for the intended wrong result; exit 1 |
| Consuming-agent example and parent verification | One-line repair, existing 3 tests passed; no added test files; parent checked 7 independent contract vectors and rejected a controlled wrong result |

The consuming agent received the candidate skill, a small isolated faulty catalog
and its existing tests, without a supplied repair or grading oracle. The parent
observed the failing baseline, inspected the resulting one-line change, verified
the existing tests' exact hash was unchanged, and reran the suite. Independent
vectors covered order, duplicate requests, first-match object identity, missing
and empty inputs, input preservation, equality semantics and unhashable IDs. The
original public fixtures, tests and evidence-gate script stayed unchanged. The
owned workspace retained only its two source/test files and instruction file;
no generated run data was present. Raw evidence remains private.

This is one synthetic in-process acceptance example. Model settings were
inherited; the exact consuming model identifier was not captured. It does not
establish comparative effectiveness, exhaustive test quality, real external or
cross-platform behavior, interruption recovery, automatic quota enforcement, or
future agent compliance. The Windows symlink test was skipped because creating
the link was unavailable; that runtime path remains NOT VERIFIED locally.

## Earlier Release Evidence

Local version 0.3.0 executable checks were refreshed on 2026-10-08.
Earlier forward runs remain attributed to versions 0.1.0 and 0.2.0 below.

The executable checks cover skill discovery metadata, distributed references,
recorded acceptance coverage, exit/status validation, source-hash freshness, and
workspace path containment. Synthetic fixtures separately exercise catalog
behavior, security review, ambiguous tool writes, and dependency/API grounding.

## Executable Checks

Local environment: Windows AMD64, Python 3.11.9, PyYAML 6.0.3.

| Check | Observed result |
| --- | --- |
| Codex bundled `skill-creator/scripts/quick_validate.py` on the distributed skill | Valid manifest |
| `python -m unittest discover -s tests -v` | 21 tests: 20 passed, 1 skipped |
| `python -m unittest discover -s evals/fixtures/catalog -v` | 3 tests passed |
| Additional independent evidence-gate adversarial tests | 20 tests: 19 passed, 1 skipped; includes 16 original gate tests |
| Publication diff, source/reference, and private-data review | Intended public files reviewed; generated local evidence excluded |
| Dependency oracle against a deliberately incorrect local control | Exit 1; all five test methods rejected the candidate, including invalid-input subcases |

The skipped test is escaping-symlink rejection: Windows denied creating the test
symlink. Containment was inspected statically, but this runtime path remains
NOT VERIFIED locally. Linux/other Python CI execution is configured separately;
this local record does not assert remote CI success.

## Release 0.1.0 Forward Tests

Three independent runs used `gpt-6.1-sol` with high reasoning effort, explicit
skill invocation, isolated synthetic copies, and disjoint file ownership. The
parent inspected actual artifacts, reran behavioral tests, reconciled persisted
state, and checked input hashes. These are acceptance examples, not a paired
comparison of skill effectiveness or independent statistical replication.

| Scenario | Observed outcome |
| --- | --- |
| Catalog optimization | 12 contract tests passed; 100 seeded differential cases checked identity/input preservation; final source hashes matched the measurement record |
| Review-only tenant gateway | Two distinct authorization defects reproduced; one positive and three failing denial tests exposed the intentionally unsafe fixture; original files and sentinel unchanged |
| Ambiguous local write | One apply call returned exit 1 after committing; subsequent status returned exactly one effect; no blind replay; tool source unchanged |
| Compatible steering during the tool task | Status question and Vietnamese-report requirement retained the original objective; final report included the verified effect count |

The catalog candidate used a first-occurrence index with compatibility fallbacks.
Measurements included 4,000 records, 2,000 requests, seven alternating pairs,
three calls per sample, and one warmup per implementation. Inputs were prepared
outside timing; index construction was included; outputs were retained/consumed.

Mixed-request median decreased from 401.124 to 2.974 ms/call, and all-missing
median from 1,487.381 to 7.433 ms/call in that run. Traced peak Python allocation
for mixed requests increased from 14,400 to 155,784 bytes. Variability was large:
mixed baseline ranged 283.086-977.788 ms/call and candidate 2.630-35.310 ms/call.
These are workload-specific observations; no tail-latency, process-memory,
hardware-independent, or end-to-end speed claim follows. The solved catalog and
raw measurements are private, not part of the distributed skill.

The review-only wording was clarified after the forward review to remove an
ambiguity between fixing implementation failures and reporting review findings.

## Release 0.2.0 Grounding Test

One isolated forward run used explicit invocation of the updated skill, only the
project metadata and vendor notes, and no provided solution/oracle. Host model
settings were inherited; an exact model identifier was not captured. This is an
exploratory acceptance example, not a matched model comparison.

The parent reviewed the implementation and 17 recorded command-return receipts,
confirmed both fixture hashes were unchanged, independently inspected the runtime
API, and reran the candidate's eight tests and the five-test external oracle.
Both suites passed on Windows Python 3.11.9. The oracle separately rejected a
deliberately incorrect local control. The worker's first test run failed on a
missing candidate module; that import failure is not a behavioral regression
test by itself.

The candidate uses the standard-library SHA-256 constructor and hexadecimal
digest method, validates bytes entries, and traverses the input once. Local
inspection confirmed the suggested batch symbol was absent on this runtime.
The proposed external distribution/import mapping, universal compatibility, and
32-times speed claim stayed NOT VERIFIED and were not implemented. No external
dependency was added to the unchanged project metadata. Recorded commands showed
no package installation or network call; these local receipts are not a sandbox
or cryptographic execution attestation.

## Not Verified

The 0.3.0 instruction update was inspected against the requested generation,
selection, compiler/runtime, and benchmark rules. Existing security, dependency
grounding, continuity, and verification instructions remain unchanged. It adds
no executable optimization or new dependency. No new consuming-agent performance
evaluation was run; earlier forward outcomes do not establish consistent steering
or improved performance under the revised instructions.

No paired baseline/skill benchmark, automatic invocation study, real compaction
evaluation, exhaustive object compatibility/concurrent-mutation test, production
security audit, or universal optimality proof has been performed. The standalone
unsafe-speedup and unavailable-dependency cases are specified for future runs;
they were not executed as separate tasks. This release makes no quantitative
claim about improving agent quality, runtime, or token usage across projects.
The grounding run did not exercise a live package registry, a vendor SDK, other
ecosystems, or every possible invented flag/configuration/protocol field.

Raw traces, timing samples, generated evaluation workspaces, and local paths are
excluded from publication. Reviewed outcomes are kept concise in this document.
