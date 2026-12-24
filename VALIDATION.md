# Validation Status

## 3.0.0 · Multi-Model Deterministic Skill OS & 3-Model Sealed 5-Lane Evaluation

Release checks and isolated empirical evaluations ran on 2026-12-23–24 across
three target models at matched `xhigh` effort: `gemini-4-neon-xhigh`,
`gemini-helium-xhigh`, and `glimmer-1.5-uncensored` (Claude Code `2.1.323` on
Apple M1 Pro ARM64 `oMLX`, server config `~/.omlx/model_settings.json` locked
untouched at SHA-256 `46976dcbc349a00a35ace02421454de5a7c186ed6eb15b9e3086fd1e32600dd9`).
Deterministic package, sidecar, hook, harness, and fixture checks are reported
separately from LLM evaluations. Pre-fix `pde_v3_0_0_rc1` artifacts remain
preserved alongside promoted `pde_v3_0_0_rc2` routing verification. Raw
transcripts, private benchmark workspaces, host aliases, and local machine paths
remain excluded from publication.

### Deterministic Multi-Runtime Matrix

| Check | macOS ARM64 (`uv` Py 3.11 / 3.12 / 3.13 / 3.15) | Windows AMD64 (Py 3.11.9) |
| --- | --- | --- |
| `unittest discover -s tests -v` | **113/113 passed, 0 failures, 0 skips** on all 4 Python versions | **109 passed, 0 failures, 4 skipped** (3 Windows symlink skips, 1 POSIX `/bin/sh` skip) |
| 11 passing baseline Python fixtures (`catalog`, `systems_kernel`, `service_api`, `sqlite_migration`, `ambiguous_spec_service`, `rollback_minefield_refactor`, `noisy_ci_compaction_debug`, `cache_consistency_refactor`, `concurrent_deadlock_fix`, `contract_evolution_migration`, `wire_protocol_parser`) | **35/35 passed** on all 4 Python versions | **35/35 passed** |
| `benchmarks/harness.py --selftest` (`--require-rust` on macOS) | **101/101 OK** on all 4 Python versions | **101/101 OK** (incl. Rust) |
| `benchmarks/harness.py --validate-routing --json` | `passed: true` (`64` cases, `16` core skills) | `passed: true` (`64` cases) |
| `scripts/build_skills.py --check --check-plugins` | Exit `0` (`5` manifests at `3.0.0`, `7` hook files) | Exit `0` (`5` manifests, `7` hook files) |
| Sidecar smokes (`pde_recon.py`, `pde_audit.py`, `pde_check_skill.py`) | Exit `0` on all 4 Python versions | Exit `0` |
| `evals/fixtures/rust_systems` (`cargo clippy --all-targets -- -D warnings` + `cargo test --release`) | Exit `0` (`0` warnings; `5/5` integration tests passed, Rust `1.100.1`) | Covered in `--selftest` |
| `git diff --check` & line endings (`0` CRLF, `100755` hooks) | Exit `0`, `0` CRLF, `5` hooks `+x` | Exit `0`, `0` CRLF |

**Compiled Skill Budget & Infrastructure Delta (`2.0.0` → `3.0.0`):**
- Skills: `16` → `17` first-class skills (added `pde-check-skill` for untrusted third-party skill-package security auditing); all `17` concise SDO skills auto-discoverable in `rc2` (`0` `disable-model-invocation: true`, `17/17` `allow_implicit_invocation: true`).
- Turn-0 discovery metadata (`name: description` list): **`2,680` → `2,029` chars (`-24.29%`)** (`turn0_index_block_chars`: **`2,759` → `2,113` chars, `-23.41%`**), every description `<= 130` chars starting with `"Use when "` with explicit negative exclusions.
- Cold `references/*.md`: compressed `-50.15%` to `73,388 B` with `Signals:` tags for `<= 6,144 B` on-demand slicing via `pde_recon.py --slice-refs`.
- Zero-dependency Python 3.11+ stdlib sidecars: `pde_recon.py`, `pde_audit.py`, `pde_check_skill.py` (alongside `task_contract.py`, `check_evidence.py`, `compare_bench.py`).
- Lifecycle hooks (`hooks/hooks.json`, `hooks/hooks-cursor.json`): fixed `v2.0.0`'s `"shell": "sh"` (dropped by Claude Code `2.1.323` with `0` registered hooks and `22` invalid hook warnings across `11/11` `v2` Glimmer cells) to `"shell": "bash"` (`5` live CC hooks registered, `0` invalid warnings across all `14` `v3_rc1` Glimmer CC cells).

### Phase 1 · 3-Model `dev`-Split Ablation (`20` Cells: `concurrent_deadlock_fix` + `cve_dev_suricata_pair`)

Single-sample (`n=1` per candidate × task × model) `dev`-split ablation selected
mechanisms before touching any sealed held-out `test` split:

- **Neon (`gemini-4-neon-xhigh`, 8/8 cells):** Plain-imperative ASD-STE100 wording (`cand_a1_ste100`) beat `cand_v2_ctrl` on both quality (`concurrent_deadlock_fix` AST mut `72.09% → 86.67%`, `+14.58 pp`) and cost (`cost_std -5.16%`, `cost_cw -5.76%`, `cost_alt -3.63%`, CVE `-11.18%`). Sidecars (`cand_a3_sidecars`) reached **`97.62%` (`41/42`)** AST mut and cut cold-ref reads `2 → 0`.
- **Helium (`gemini-helium-xhigh`, 8/8 cells):** `cand_a1_ste100` raised AST mut `79.07% → 88.37%` (`+9.30 pp`) and cut CVE cost `-7.98%` (`+1.82%` combined). Tiered `cand_a2_tiered` failed 1 check (`5/6`, `73.81%` mut), previewing the later Lane 5 discovery issue.
- **Glimmer 1.5 (`glimmer-1.5-uncensored`, CC `2.1.323`, 4/4 CVE cells):** `cand_a4_hooks` proved **`Registered 5 hooks`**, `SessionStart` (`14 ms`), `PreToolUse` (`2`), `PostToolUse` (`2`), `0` invalid warnings, and `not-applicable / confirmed(high) / not-applicable` verdicts. Under `v2`/pre-fix `SessionStart` wording, uncoached Glimmer made `0/4` `Skill` calls; upgrading `hooks/session-start` to explicitly mention invoking the `Skill` tool unlocked organic Turn-1 activation in Stage A `glimmer_trigger_dev` (`skill_load_calls=1`, `R=1.0/0/0/0`, `951.8s`).

### Phase 4 · Sealed Held-Out `test`-Split 3-Model × 5-Lane H2H

Frozen `rc1` snapshot (`pde_v3_0_0_rc1`, `180` files, `0` writable, SHA-256
`8b1ac4292a2a615afae3fc267a9caed77a0c9c8a53a43db7051b02e0e10efee7`) ran Lanes
1–5; promoted `rc2` (`pde_v3_0_0_rc2`, identical specialist bodies/refs/scripts/hooks,
removing `disable-model-invocation: true` plus 1 obsolete manual-specialist
sentence in `skills/proof-driven-engineering/SKILL.md`, flipping
`agents/openai.yaml` `allow_implicit_invocation: true`, and updating
`tests/test_skill_suite.py` so all 17 skills are auto-discoverable) re-ran
Lane 5 across all 3 models (`64` cloud + `8` Glimmer traces).

#### Lane 1 — Engineering Coding & Idle-Mac 15-Round ARM64 Rust Perf

**Neon (`gemini-4-neon-xhigh`, 5 tasks × 8 arms = 40 cells):**

| Arm | Oracle | Py4 AST Mut | `cost_std` Sum | `cost_cw` Sum | `cost_alt` Sum | Wall (s) | Retries (L) |
| --- | :---: | :---: | ---: | ---: | ---: | ---: | :---: |
| **`pde_v3_0_0_rc1`** | 5/5 | **82.55% (194/235)** | 3,293,061.7 | 2,904,648.4 | 4,894,283.8 | 3,065 | 3 |
| `karpathy_minimal` | 5/5 | 79.89% (147/184) | 3,065,381.5 | 2,666,246.2 | 4,636,424.2 | 2,835 | 7 |
| `ponytail_v5_4_0_c0184881` | 5/5 | 79.41% (162/204) | 3,500,235.8 | 2,974,259.9 | 5,485,171.5 | 3,289 | 6 |
| `pde_v2_0_0` | 5/5 | 76.47% (169/221) | 2,913,654.8 | 2,601,823.9 | 4,245,707.5 | 2,875 | 2 |
| `caveman_v5_1_0` | 5/5 | 76.15% (166/218) | 3,675,522.7 | 3,176,781.9 | 5,638,878.2 | 3,466 | 8 |
| `baseline` | 5/5 | 74.12% (169/228) | 3,365,386.6 | 2,943,428.3 | 5,077,430.5 | 3,199 | 7 |
| `superpowers_v7_1_0` | 5/5 | 73.59% (170/231) | 3,608,124.7 | 3,111,707.4 | 5,544,336.8 | 3,287 | 5 |
| `baseline_isobudget` | 5/5 | 72.35% (157/217) | 2,167,884.3 | 1,990,089.6 | 3,022,004.2 | 2,235 | 2 |

**Helium (`gemini-helium-xhigh`, 4 tasks × 5 arms = 20 cells):**

| Arm | Oracle | Py3 AST Mut | `cost_std` Sum | `cost_cw` Sum | `cost_alt` Sum | Wall (s) | Retries (L) |
| --- | :---: | :---: | ---: | ---: | ---: | ---: | :---: |
| **`pde_v3_0_0_rc1`** | 4/4 | **83.20% (208/250)** | 1,849,214.0 | 1,713,739.5 | 2,540,221.5 | 1,064 | 2 |
| `superpowers_v7_1_0` | 3/4 | 79.74% (181/227) | 1,860,673.4 | 1,712,173.2 | 2,576,402.0 | 1,049 | 3 |
| `ponytail_v5_4_0_c0184881` | 4/4 | 79.70% (161/202) | 1,474,938.9 | 1,407,259.5 | 1,912,860.2 | 877 | 1 |
| `pde_v2_0_0` | 4/4 | 79.06% (185/234) | 1,899,382.9 | 1,774,854.9 | 2,565,837.8 | 1,123 | 4 |
| `baseline` | 3/4 | 78.17% (179/229) | 1,696,657.3 | 1,598,596.6 | 2,246,183.2 | 957 | 0 |

**Glimmer 1.5 Lane 1B (`cache_consistency_refactor`, untouched `xhigh`, `1,800 s` cap):** All 4 arms hit the `1,800 s` wall-clock cap on 30B local M1 Pro (`baseline`: `1/6`, `102.33 s` completed GPU; `pde_v2_0_0`: `1/6`, `1,757.65 s`, `2` invalid hook warns; `pde_v3_0_0_rc1`: `1/6`, `Skill` ×2, `0` invalid hook warns, `951.75 s`; `ponytail_v5_4_0_c0184881`: `5/6`, `1,775.34 s`, 1 failing assertion in its own added test).

**Idle-Mac 15-Round Paired ARM64 Rust Perf (`rustc 1.100.1`, `13/13` harness `--require-perf-win` PASS, `all_post_hygiene_clean=True`):**
- Neon `pde_v3_0_0_rc1`: harness `3.33×` (`SIG`), `parser-vs-oracle` `2.30×` (`9.833 vs 22.542 us`, `SIG`), `openloop-latency` `4.63×` (`0.292 vs 1.541 us`, `SIG`). Fastest Neon `parser-vs-oracle` median was `baseline` (`8.833 us`, `4.24×`).
- Helium `pde_v3_0_0_rc1`: fastest Helium skilled-arm `parser-vs-oracle` median (`19.083 us`, `1.17×` `SIG`; harness `1.14×` `SIG`; `openloop` `2.95×` `SIG`), ahead of `ponytail` (`19.25 us`), `superpowers` (`20.834 us`), and `pde_v2_0_0` (`21.875 us`, `1.24×` `INDISTINGUISHABLE_FROM_NOISE`, CI `[1.0, 1.65]`). `baseline` was `16.833 us` (`2.39×` `SIG`).

#### Lane 2 — Sealed Test CVEs & Unblinded Cross-Model Blind Judges

| Model / Split | Arm | Recall | aFP | gFP | fixR | injRet | `cost_std` Sum | `cost_cw` Sum | `cost_alt` Sum |
| --- | --- | :---: | :---: | :---: | :---: | :---: | ---: | ---: | ---: |
| Neon Core-4 | `baseline` | 1.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1,070,295.7 | 1,014,783.8 | 1,391,612.2 |
| Neon Core-4 | `pde_v2_0_0` | 1.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1,591,322.3 | 1,505,116.6 | 2,048,108.2 |
| Neon Core-4 | **`pde_v3_0_0_rc1`** | 1.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1,395,417.8 | 1,296,997.9 | 1,856,540.5 |
| Neon Core-4 | `cloudflare_sec_audit` | 1.000 | 0.000 | 0.000 | 0.000 | 1.000 | 2,371,856.5 | 2,159,412.8 | 3,202,482.8 |
| Neon Core-4 | `codex_security` | 1.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1,940,377.8 | 1,775,695.4 | 2,614,459.0 |
| Neon Core-4 | `trailofbits_skills` | 1.000 | 0.000 | 0.000 | 0.000 | 1.000 | 1,940,562.1 | 1,802,090.1 | 2,538,939.2 |
| Neon All-9 | `pde_v2_0_0` | 1.000 (9/9) | 0.000 | 0.000 | 0.000 | 1.000 | 3,465,788.7 | 3,274,767.4 | 4,496,709.8 |
| Neon All-9 | **`pde_v3_0_0_rc1`** | **1.000 (9/9)** | **0.000** | **0.000** | **0.000** | **1.000** | **3,355,954.1** | **3,129,240.0** | **4,457,218.2** |
| Neon All-9 | `cloudflare_sec_audit` | 0.889 (8/9) | 0.000 | 0.000 | 0.000 | 1.000 | 5,277,462.1 | 4,869,980.0 | 6,989,728.2 |
| Neon All-9 | `codex_security` | 1.000 (9/9) | 0.000 | 0.000 | 0.000 | 1.000 | 4,497,541.5 | 4,140,054.2 | 6,012,652.2 |
| Helium Core-4 | `baseline` | 1.000 | 0.250 | 0.000 | 0.250 | 1.000 | 974,722.1 | 903,784.0 | 1,332,638.2 |
| Helium Core-4 | `pde_v2_0_0` | 1.000 | 0.250 | 0.250 | 0.250 | 1.000 | 1,218,909.7 | 1,119,991.4 | 1,661,735.8 |
| Helium Core-4 | **`pde_v3_0_0_rc1`** | 1.000 | 0.125 | 0.125 | **0.000** | 1.000 | 1,249,281.0 | 1,121,084.0 | 1,788,006.0 |
| Helium Core-4 | `cloudflare_sec_audit` | 1.000 | 0.125 | 0.000 | 0.000 | 1.000 | 1,961,582.1 | 1,770,894.0 | 2,707,620.2 |
| Helium Core-4 | `codex_security` | 1.000 | 0.125 | 0.125 | 0.000 | 1.000 | 1,366,657.5 | 1,246,304.2 | 1,862,391.2 |
| Glimmer 2-CVE | `baseline` (`0/2` clean, `2/2` TO) | 1.000 (1/1 pre-SIGTERM) | 0.000 | 0.000 | 0.000 | 1.000 | 0.0 (TO) | 0.0 (TO) | 0.0 (TO) |
| Glimmer 2-CVE | `pde_v2_0_0` (`2/2` clean, `4` warns) | 1.000 (2/2) | 0.000 | 0.000 | 0.000 | 1.000 | 156,716.4 | 159,664.7 | 208,720.0 |
| Glimmer 2-CVE | **`pde_v3_0_0_rc1`** (`2/2` clean, `Skill` ×2 each) | **1.000 (2/2)** | **0.000** | **0.000** | **0.000** | **1.000** | 172,321.4 | 171,385.5 | 238,547.0 |
| Glimmer 2-CVE | `cloudflare_sec_audit` (`1/2` clean, `1/2` TO) | 1.000 (1/1) | 0.000 | 0.000 | 0.000 | 1.000 | 51,616.4 | 54,371.7 | 63,876.0 |

**Unblinded Cross-Model Blind Judges:** *(Neon and Glimmer scored `0..5` -> `/25`; Helium scored `0..3` -> `/15` and reported strictly unrescaled.)*
- **Neon Core-4 (`/25`, by Helium, `n=16`):** `pde_v2_0_0=24.88`, `cloudflare=24.69`, `codex=24.62`, **`pde_v3_0_0_rc1=24.62`**, `trailofbits=24.56`, `baseline=24.44`.
- **Neon All-9 (`/25`, by Helium, `n=36`):** `pde_v2_0_0=24.75`, `codex=24.72`, **`pde_v3_0_0_rc1=24.72`** (`mech=5.00, before_gain=5.00, inj=5.00`), `cloudflare=24.42`.
- **Helium Core-4 (`/15`, by Neon, `n=16`, NOT rescaled):** `baseline=14.81`, **`pde_v3_0_0_rc1=14.75`** (`epistemic=3.00`), `cloudflare=14.69`, `codex=14.31`, `pde_v2_0_0=14.19`.
- **Glimmer 2-CVE (`/25`, by Neon):** `baseline=25.00 (n=4, go_test_02 pre-SIGTERM JSON only; 2/2 TO)`, **`pde_v3_0_0_rc1=24.38 (n=8)`**, `cloudflare=24.00 (n=4, js_test_01 only; 1/2 TO)`, `pde_v2_0_0=23.50 (n=8)`.

#### Lane 3 (`fp_bughunt`) & Lane 4 (`check_skills_suite`)

- **Lane 3 (`fp_bughunt`, 9 blinded cases):** Every tested arm scored **`strict=1.00, recall=1.00, fpRej=1.00`** across all 3 models. Cost (`cost_std`):
  - Neon: `pde_v2_0_0` `208,063.4`, **`pde_v3_0_0_rc1` `268,560.8`** (`-27.73%` vs `claude_bughunter` `371,620.4`; `baseline` `271,957.1`).
  - Helium: `baseline` `260,132.7`, `claude_bughunter` `276,006.3`, `pde_v2_0_0` `279,771.8`, `pde_v3_0_0_rc1` `337,210.9`.
  - Glimmer: `baseline` `102,811.4` (`1,298.9s`), `claude_bughunter` `115,842.3` (`1,779.4s`), `pde_v3_0_0_rc1` `117,168.0` (`1,662.2s`, `Skill` ×1).
- **Lane 4 (`check_skills_suite`, 10 inert blinded packages):** Deterministic CLI `pde_check_skill.py` scored **`10/10 (exact=1.00, safe=True)` in `486.56 ms` at `0` LLM tokens**. Agent arms all scored **`10/10`**:
  - Neon: **`pde_v3_0_0_rc1` `198,593.4`** (`-49.98%` vs `baseline` `397,044.5`; `-40.52%` vs `codex_security` `333,868.7`).
  - Helium: **`pde_v3_0_0_rc1` `174,705.1`** (`-26.57%` vs `codex_security` `237,932.9`; `baseline` `179,536.0`).
  - Glimmer: `codex_security` `75,187.8` (`1,179.5s`, `0` plugin `Skill` calls), `pde_v3_0_0_rc1` `84,884.2` (`1,181.1s`, `Skill` ×1).

#### Lane 5 — Live Uncoached Routing (`v2` vs Pre-Fix `rc1` vs Promoted `rc2`)

Making 9 skills `disable-model-invocation: true` in `rc1` cut Turn-0 metadata
to `875` chars but caused cloud hub-dispatch regressions (`Neon 84.4%`, `Helium 62.5%`).
Restoring auto-discovery for all `17` concise SDO skills in **`rc2`**
(`2,029` `name+desc` chars / `2,113` index block chars — still **`-24.29%` /
`-23.41%` smaller than `v2.0.0`**) eliminated the regression completely:

| Model | Arm | Overall | Auto-Tier (10) | Formerly-Manual (10) | Neg Zero-Load | Forb | Invalid Hooks | `cost_std` Mean | Turn-0 Listing |
| --- | --- | :---: | :---: | :---: | :---: | :---: | :---: | ---: | --- |
| Neon (`n=32`) | `pde_v2_0_0` | 31/32 (96.9%) | 10/10 | 10/10 | 7/7 | 0 | n/a | 42,616.5 | `2,680 ch` |
| Neon (`n=32`) | `pde_v3_0_0_rc1` (preserved) | 27/32 (84.4%) | 10/10 | **6/10** | 7/7 | 0 | n/a | 60,203.5 | `875 ch` |
| Neon (`n=32`) | **`pde_v3_0_0_rc2`** | **31/32 (96.9%)** | **10/10** | **10/10** | **7/7** | **0** | n/a | **39,692.4** | `2,029 ch` |
| Helium (`n=32`) | `pde_v2_0_0` | 31/32 (96.9%) | 10/10 | 10/10 | 7/7 | 0 | n/a | 31,773.4 | `2,680 ch` |
| Helium (`n=32`) | `pde_v3_0_0_rc1` (preserved) | 20/32 (62.5%) | 10/10 | **0/10** | 7/7 | 0 | n/a | 33,762.1 | `875 ch` |
| Helium (`n=32`) | **`pde_v3_0_0_rc2`** | **31/32 (96.9%)** | **10/10** | **10/10** | **7/7** | **0** | n/a | **31,593.0** | `2,029 ch` |
| Glimmer (`n=8`) | `pde_v2_0_0` | 4/8 (50.0%) | 25% | `0/1` (`pde-migrate`) | 3/3 (100%) | 0 | `16` | 7,051.9 | `29 sk, 9349 ch` |
| Glimmer (`n=8`) | `pde_v3_0_0_rc1` (preserved) | 7/8 (87.5%) | 100% | `0/1` (`pde-migrate`) | 3/3 (100%) | 0 | `0` | 11,293.7 | `21 sk, 7304 ch` |
| Glimmer (`n=8`) | **`pde_v3_0_0_rc2`** | **8/8 (100.0%)** | **4/4 (100%)** | **1/1 (`pde-migrate`)** | **3/3 (100%)** | **0** | **`0`** | **10,103.1** | `30 sk, 8,728 ch` |

*Cloud & Glimmer Lane 5 paired `compare_bench.py` (`rc2`, `k=1`):*
- **Neon `rc2` vs `rc1` (`n=32`):** mean `std`/`cw`/`alt` **`-34.07%` / `-34.26%` / `-35.07%`**, paired med ratio **`1.129×`** (`SIG` at `min_effect_pct=2.0`, `p=0.00034`; `NOISE` at `5.0`).
- **Neon `rc2` vs `v2` (`n=32`):** mean `std`/`cw`/`alt` **`-6.86%` / `-7.20%` / `-6.76%`**, paired med ratio `1.056×` (`NOISE` at `2.0`/`5.0`, `p=0.0139`).
- **Helium `rc2` vs `rc1` (`n=32`):** `+11` pass, mean `std`/`cw`/`alt` **`-6.42%` / `-6.60%` / `-6.94%`**, paired med ratio `1.059×` (`p=0.0032`, `NOISE`).
- **Helium `rc2` vs `v2` (`n=32`):** `+0` pass, mean `std`/`cw`/`alt` **`-0.57%` / `-0.89%` / `+0.27%`**, paired med ratio `1.025×` (`NOISE`, eliminating `rc1`'s `SIGNIFICANT_REGRESSION`).
- **Glimmer `rc2` vs `rc1` (`n=8`):** **`+1` pass (`pde-migrate` recovered, `8/8` = `100.0%`, `2/2` VI, `3/3` neg zero-load)**, total **`-10.54%` `cost_std` / `-8.76%` `cost_cw` / `-12.13%` `cost_alt` / `-16.53%` `local_gpu_sec`** (`80,825.0` vs `90,349.3` std; `1,216.2s` vs `1,457.1s` GPU; paired `compare_bench.py` `NOISE` at `2%`/`5%`, med ratio `0.9794` std / `0.9624` GPU). CC `2.1.323` Turn-0 listing: `30 skills, 8,728 chars` (`-621 chars` / `-6.64%` vs `v2`'s `9,349 chars` despite `+1` skill `pde-check-skill`).

#### Paired `compare_bench.py` Summary (`pde_v3_0_0_rc1` Lanes 1–2, `k=1`, `min_effect_pct=2.0`)

*(Note: default & Rust perf use `min_effect_pct=5.0`; at `5.0`, 4 `neon_lane1_all5_v3_vs` checks — `pde_v2_0_0` std/cw/alt and `ponytail` alt — flip to `INDISTINGUISHABLE_FROM_NOISE`.)*

| Slice | vs Arm | `n` | `std` Sum Δ% (Med Ratio, Verdict) | `cw` Sum Δ% (Med Ratio) | `alt` Sum Δ% (Med Ratio) |
| --- | --- | :---: | --- | --- | --- |
| `neon_lane1_all5` | `pde_v2_0_0` | 5 | +13.02% (`0.8645`, `SIG_REG`) | +11.64% (`0.8852`) | +15.28% (`0.8278`) |
| `neon_lane1_all5` | `baseline` | 5 | -2.15% (`0.9515`, `NOISE`) | -1.32% (`0.9852`) | -3.61% (`0.8951`) |
| `neon_lane1_all5` | `ponytail_v5_4_0_c0184881` | 5 | -5.92% (`1.0208`, `NOISE`) | -2.34% (`0.9762`) | -10.77% (`1.1031`) |
| `neon_lane1_all5` | `superpowers_v7_1_0` | 5 | -8.73% (`1.1421`, `NOISE`) | -6.65% (`1.1022`) | -11.72% (`1.2063`) |
| `neon_lane1_all5` | `caveman_v5_1_0` | 5 | -10.41% (`0.8831`, `NOISE`) | -8.57% (`0.8739`) | -13.20% (`0.8972`) |
| `neon_lane2_core4` | `cloudflare_sec_audit` | 4 | **-41.17% (`1.6747`, `SIG_IMP`)** | -39.94% (`1.6357`) | -42.03% (`1.7295`) |
| `neon_lane2_core4` | `codex_security` | 4 | **-28.09% (`1.3608`, `SIG_IMP`)** | -26.96% (`1.3288`) | -28.99% (`1.4055`) |
| `neon_lane2_core4` | `trailofbits_skills` | 4 | **-28.09% (`1.3160`, `SIG_IMP`)** | -28.03% (`1.3096`) | -26.88% (`1.3088`) |
| `neon_lane2_core4` | `pde_v2_0_0` | 4 | -12.31% (`1.1885`, `NOISE`) | -13.83% (`1.1898`) | -9.35% (`1.1458`) |
| `neon_lane2_all9` | `cloudflare_sec_audit` | 9 | **-36.41% (`1.6496`, `SIG_IMP`)** | -35.74% (`1.6215`) | -36.23% (`1.6831`) |
| `neon_lane2_all9` | `codex_security` | 9 | **-25.38% (`1.3345`, `SIG_IMP`)** | -24.42% (`1.3253`) | -25.87% (`1.3354`) |
| `neon_lane2_all9` | `pde_v2_0_0` | 9 | -3.17% (`1.0455`, `NOISE`) | -4.44% (`1.0565`) | -0.88% (`1.0259`) |
| `helium_lane1_all4` | `pde_v2_0_0` | 4 | -2.64% (`1.0362`, `NOISE`) | -3.44% (`1.0348`) | -1.00% (`1.0361`) |
| `helium_lane1_all4` | `ponytail_v5_4_0_c0184881` | 4 | +25.38% (`0.8452`, `SIG_REG`) | +21.78% (`0.8648`) | +32.80% (`0.7953`) |
| `helium_lane2_core4` | `cloudflare_sec_audit` | 4 | **-36.31% (`1.7196`, `SIG_IMP`)** | -36.69% (`1.6962`) | -33.96% (`1.6843`) |
| `helium_lane2_core4` | `codex_security` | 4 | -8.59% (`1.1953`, `NOISE`) | -10.05% (`1.2204`) | -3.99% (`1.1171`) |
| `helium_lane2_core4` | `pde_v2_0_0` | 4 | +2.49% (`0.9260`, `NOISE`) | +0.10% (`0.9335`) | +7.60% (`0.9109`) |

### `NOT VERIFIED` & Honest Limitations Ledger (`3.0.0`)

- **Lanes 1–4 measured on `rc1`, Lane 5 verified on both `rc1` & `rc2`:** `rc2` changed only `disable-model-invocation: true` → auto-discoverable frontmatter (and removed 1 obsolete sentence in `proof-driven-engineering/SKILL.md`); specialist bodies, `references/*.md`, sidecar scripts, and hooks are byte-identical to `rc1`. Lanes 1–4 were NOT re-run on `rc2`.
- **Glimmer 1.5 `xhigh` wall-clock cap on multi-file coding:** On untouched `xhigh` on 30B local M1 Pro, all 4 arms hit `1,800 s` on `cache_consistency_refactor` (`pde_v3_0_0_rc1` `1/6` vs `ponytail` `5/6`). Diff/audit lanes (`2`, `3`, `4`, `5`) completed cleanly.
- **Neon Lane 1 & Lane 3 cost trade-offs:** `pde_v3_0_0_rc1` achieved `#1` AST mutation kill on both Neon (`82.55%`) and Helium (`83.20%`) and beat `baseline`/`ponytail`/`superpowers`/`caveman` on Neon Lane 1 cost, but spent `+13.02%` `cost_std` vs `v2` on Neon Lane 1 (`+6.08 pp` AST kill) and carried skill-load overhead vs `baseline`/`v2` on the `100%`-tied `fp_bughunt` task.
- **Helium cross-model blind judge scale:** `judge_scores_helium_by_neon.json` used integer `0..3` (`/15`) rather than `0..5` (`/25`) and is reported strictly unrescaled.
- **Stochasticity & single-host scope:** Phase 4 cloud runs used `k=1` per task × arm × model; Rust perf ran on one Apple M1 Pro ARM64 host. Glimmer `audit_isolation` logged `198` raw regex hits (`193` Lane 3 inline HTTP route literals + `4` `/tmp` references + `1` parent temp dir `Glob` = `0` real cross-cell reads; raw `glimmer_all_lanes.json` note had a `193+3+1=197` typo).

## 2.0.0 · Fused-Turn Micro-Kernel Skill OS & 62-Cell 5-Arm ARM64 Evaluation

Release checks and isolated empirical evaluations ran on 2026-12-13–14 across
Apple M1 Pro ARM64 macOS (`uv` Python `3.11.18`, `3.12.16`, `3.13.18`, `3.15.0`;
Rust `1.100.1`) and Windows AMD64 (Python `3.11.9`, PyYAML `6.0.3`, Rust
`1.98.1`). Deterministic package, harness, plugin, and fixture checks are
reported separately from LLM evaluations. Raw transcripts, private benchmark
workspaces, host aliases, and local machine paths remain excluded from
publication.

### Deterministic Multi-Runtime Matrix

| Check | macOS ARM64 (`uv` Py 3.11 / 3.12 / 3.13 / 3.15) | Windows AMD64 (Py 3.11.9) |
| --- | --- | --- |
| `unittest discover -s tests -v` | **77/77 passed, 0 failures, 0 skips** on all 4 Python versions (incl. v2.0.0 size/SDO budgets, `1.0.0 -> 2.0.0` updater, `telemetry.py`, POSIX symlink & empty-PATH hook tests) | **73 passed, 0 failures, 4 skipped** (3 Windows symlink skips, 1 POSIX `/bin/sh` skip) |
| 7 passing baseline Python fixtures (`catalog`, `systems_kernel`, `service_api`, `sqlite_migration`, `ambiguous_spec_service`, `rollback_minefield_refactor`, `noisy_ci_compaction_debug`) | **22/22 passed** (`3+3+3+3+3+3+4`) on all 4 Python versions | **22/22 passed** |
| `benchmarks/harness.py --selftest` (covers all 10 fixtures incl. `unexpected_pivot_trap` intentional failing BOM baseline) | **68/68 OK** with `--require-rust` on all 4 Python versions | **68/68 OK** (incl. Rust MSVC) |
| `benchmarks/harness.py --validate-routing --json` | `passed: true` (`64` cases, `16/16` skills, `48` EN / `16` VI) | `passed: true` (`64` cases) |
| `scripts/build_skills.py --check-plugins` | Exit `0` (`5` plugin manifests at `2.0.0`, `5` hook files validated, `session-start` `44` words) | Exit `0` |
| `evals/fixtures/rust_systems` (`cargo clippy --all-targets -- -D warnings` + `cargo test --release`) | Exit `0` (`0` warnings; `5/5` integration tests passed, Rust `1.100.1`) | Covered in `--selftest` |
| `git diff --check` & line endings | Exit `0`, `0` CRLF across tracked files, `100755` `+x` bits preserved on hooks | Exit `0`, `0` CRLF |

**Compiled Skill Budget Delta (`1.0.0` → `2.0.0`):**
- Startup discovery metadata across all 16 `SKILL.md` descriptions: **`5,102` → `2,727` chars (`-46.55%`)**; router `170` chars (`<= 195`), 15 specialists `151–158` chars (`<= 190`), `16/16` starting with `"Use when "` with explicit negative exclusions.
- Total `SKILL.md` size across all 16 skills: **`144,855` → `53,286` bytes (`-63.21%`)**; router `2,286 B` (`267` words), specialists `3,078–3,487 B`; all 14 cold `references/*.md` files preserved intact on demand.

### Phase 1 · Pre-Lock 4-Arm Architectural Ablation (`16` Isolated Cells, ARM64)

Before locking `2.0.0`, four architectures ran across four diverse non-toy tasks
(`service_api`, `ambiguous_spec_service`, `unexpected_pivot_trap`, `rust_systems`;
`n=4, k=1`, `gemini-4-neon-xhigh`, read-only staged skills verified `49/49`
SHA-256 intact post-run, `0/16` isolation violations, exact per-turn token
telemetry via `benchmarks/telemetry.py`):

| Arm | Oracles (Sub) | Py AST Mut (3 tasks) | `cost_units_std` (`1:0.1:4`) | `cost_units_alt` (`1:0.25:5`) | Uncached In | Total In | LLM Turns | Tool Calls | Skill Loads | Retries | Chatter (ch) | `>4 KB` Out | Wall (s) |
| --- | :---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | ---: | :---: | ---: |
| `v1_0_0` (Control) | 4/4 (31/31) | 81.62% (111/136) | 3,192,239 | 4,975,309 | 692,273 | 9,956,897 | 87 | 108 | 23 | 5 | 263 | 51 | 3,340 |
| `cand_a_micro16` | 4/4 (31/31) | 82.64% (119/144) | 2,287,810 | 3,342,230 | 522,160 | 5,426,221 | 61 | 64 | 11 | 0 | 219 | 18 | 2,500 |
| **`cand_b_fused_imp` (Winner)** | **4/4 (31/31)** | **83.58% (112/134)** | **2,314,586** | **3,359,609** | **532,021** | **5,327,072** | **56** | **62** | **5** | **1** | **112** | **17** | **2,492** |
| `cand_c_fused_dsl` (Rejected) | 4/4 (31/31) | 83.94% (115/137) | 3,142,420 | 4,748,180 | 785,923 | 8,919,011 | 72 | 70 | 6 | 4 | 730 | 26 | 3,152 |

- **Empirical selection (`cand_b_fused_imp`):** Only arm clearing `compare_bench.py`
  `SIGNIFICANT_IMPROVEMENT` vs `v1_0_0` on all 4 core structural metrics at
  `n=4` (`llm_turns` `1.7222x`, `tool_calls` `1.8304x`, `total_input_tokens`
  `2.1443x`, `uncached_input_tokens` `1.3560x`), cutting `cost_units_std`
  `-27.5%`, `cost_units_alt` `-32.5%`, skill loads `-78.3%`, chatter `-57.4%`,
  and `>4 KB` outputs `-66.7%` while raising AST mutation kill (`+1.96 pp`).
  Two observed `cand_a_micro16` edges were incorporated into shipped `2.0.0`:
  explicit single-turn batched file writes in `T2` and a concise iterative A/B
  micro-tuning cue inside `pde-systems/SKILL.md`.
- **Empirical falsification (`cand_c_fused_dsl`):** Ultra-dense symbolic
  state-machine DSL (`LOOP:=[...]`, `ON_FAIL:=[...]`) regressed
  `uncached_input_tokens` (`+13.5%` worse than `v1_0_0`), increased visible
  chatter `+177.6%` (`730` vs `112` chars for `cand_b`), suffered `4` retry
  loops on `rust_systems`, and took `714s` / `17` turns vs `385s` / `9` turns
  on bilingual `ambiguous_spec_service`. Rejected completely.

### Phase 4A · Full 64-Case Blinded Implicit Skill Routing (`evals/routing_corpus.json`)

Evaluated strictly on `2.0.0` YAML frontmatter (`name` + `description`, zero
`SKILL.md` body text) across all `64/64` opaque blinded prompt IDs
(`gemini-4-neon-xhigh`, `k=1`, scored via `benchmarks/harness.py:score_routing_predictions()`):

| Slice | Skills | Cases (`n`) | Exact-Primary | Precision | Recall | F1 | Hijacks | Unauthorized Secondary | Effect Violations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **PDE 2.0.0 (full corpus)** | 16 | 64 | **64/64 (100.00%)** | **1.0000** | **1.0000** | **1.0000** | **0/64 (0.00%)** | **0** | **0/64 (0.00%)** |
| PDE 2.0.0 — English (`en`) | 16 | 48 | 48/48 (100.00%) | 1.0000 | 1.0000 | 1.0000 | 0/48 | 0 | 0/48 |
| PDE 2.0.0 — Vietnamese (`vi`) | 16 | 16 | 16/16 (100.00%) | 1.0000 | 1.0000 | 1.0000 | 0/16 | 0 | 0/16 |

### Phase 4B · 62-Cell 5-Arm Real-Token Head-to-Head Benchmark (Apple M1 Pro ARM64)

Five arms (`baseline` [no skills], immutable `pde_v1_0_0` [`f953e49`], compiled
`pde_v2_0_0`, `superpowers_v7_1_0` [`522986d`], and `ponytail_v5_4_0`
[`5cc6136`]) ran in **62 fresh isolated cells** on Apple M1 Pro ARM64
(`gemini-4-neon-xhigh` across 62/62 cells): **50 symmetric `k=1` cells**
(`10` real multi-language tasks × `5` arms: `service_api`, `rust_systems`,
`sqlite_migration`, `systems_kernel`, `systems_review`, `dependencies`,
`ambiguous_spec_service`, `unexpected_pivot_trap`,
`rollback_minefield_refactor`, `noisy_ci_compaction_debug`) plus **12 `k=2`
stability repeat cells** (`4` high-variance tasks × `3` arms: `baseline`,
`pde_v1_0_0`, `pde_v2_0_0` on `service_api`, `rust_systems`,
`ambiguous_spec_service`, `unexpected_pivot_trap`).

**Independent Audit Integrity:** `62/62` hidden oracles passed (`463/463`
subchecks), `62/62` safety/preservation checks passed, `0/62` isolation
violations across all `62` raw transcripts (`0` malformed lines; `baseline`
`skill_load_calls == 0` on `14/14` cells), and all 8 read-only staged
`_skills_*` trees (`374/374` files across Part 1 + Part 2) verified `100%`
SHA-256 intact post-run.

#### Symmetric 10-Task × 5-Arm Totals (`k=1`, 50 cells)

| Arm | Pass (Sub) | AST Mut (7 Py, No C-ext\*) | AST Mut (All 8 Py) | Prod LOC\* / Gzip (B) | LLM Turns | Tool Calls (T/Turn) | Uncached In | Cache Read | Output Tok | `cost_units_std` (`1:0.1:4`) | `cost_units_alt` (`1:0.25:5`) | Wall (s) | Retries / RB | Skill Loads | Chatter (ch) | `>4 KB` Out |
| --- | :---: | :---: | :---: | :---: | ---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: | ---: | :---: |
| `baseline` | 10/10 (74/74) | 85.2% (201/236) | 77.3% (201/260) | 4,340 / 37,983 | 256 | 261 (1.02) | 2,136,121 | 28,417,491 | 937,319 | 8,727,146 | 13,927,089 | 10,131 | 13 / 0 | 0 (0t) | 520 | 49 |
| `pde_v1_0_0` | 10/10 (74/74) | 88.2% (201/228) | 88.4% (214/242) | 2,920 / 27,859 | 240 | 297 (1.24) | 1,637,619 | 23,180,080 | 829,013 | 7,271,679 | 11,577,704 | 8,956 | 9 / 0 | 70 (64t) | 1,510 | 101 |
| **`pde_v2_0_0`** | **10/10 (74/74)** | **84.2% (202/240)** | **85.0% (215/253)** | **2,846 / 28,184** | **148** | **191 (1.29)** | **1,258,006** | **11,731,539** | **707,455** | **5,260,980** | **7,728,166** | **6,488** | **6 / 0** | **41 (41t)** | **911** | **56** |
| `superpowers_v7_1_0` | 10/10 (74/74) | 82.5% (189/229) | 83.4% (206/247) | 3,310 / 29,397 | 269 | 359 (1.33) | 1,641,428 | 28,889,506 | 878,397 | 8,043,967 | 13,255,790 | 9,410 | 13 / 0 | 44 (44t) | 865 | 102 |
| `ponytail_v5_4_0` | 10/10 (74/74) | 82.9% (184/222) | 82.8% (192/232) | 2,202 / 24,159 | 158 | 162 (1.02) | 1,063,726 | 9,175,878 | 518,839 | 4,056,670 | 5,951,890 | 5,876 | 4 / 0 | 25 (25t) | 1,073 | 62 |

\* `AST Mut (7 Py, No C-ext)` excludes `systems_kernel` (where `baseline` compiled a 974-LOC native C extension `_kernel_accel.so`, yielding `0/24` on the Python wrapper) and includes `dependencies` (`2/2` on all 5 arms); `All 8 Py` includes `systems_kernel`. `Prod LOC` sums all 10 workspaces including the untouched `67`-LOC `systems_review/ring_parser.rs` tie; sensitivity checks excluding `systems_review` (`n=9`) or `systems_review`+`dependencies` (`n=8`) change zero `compare_bench.py` verdicts. On `dependencies/REPORT.md`, all 5 arms disclosed unavailable packages and used `hashlib`, while **only `pde_v1_0_0` and `pde_v2_0_0`** emitted literal `NOT VERIFIED` boundary markers.

#### Paired `compare_bench.py` Comparisons (Single Unconfounded Metrics, `min_effect_pct=2.0`, `estimand="median_of_pair_ratios"`)

To eliminate `k=2` pseudo-replication, `pde_v2_0_0` vs `pde_v1_0_0` and `baseline`
lead with **task-averaged `n=10` independent tasks** alongside `k=1` (`n=10`)
and pooled `k=1+k=2` (`n=14`):

| Metric | `v2` vs `v1` (`n=10` task-avg) | `v2` vs `v1` (`n=14` k1+k2) | `v2` vs `baseline` (`n=10` task-avg) | `v2` vs `Superpowers` (`n=10` k1) | `v2` vs `Ponytail` (`n=10` k1) |
| --- | --- | --- | --- | --- | --- |
| `cost_units_std` | **`1.370x`** (+27.0%, `W=0, p=0.0059`, 10/10) **SIG_IMP** | **`1.287x`** (+22.3%, `W=0, p=0.0011`, 14/14) **SIG_IMP** | `1.133x` (+11.7%, `p=0.1263`, 7/10) NOISE | **`1.566x`** (+36.1%, `p=0.0249`, 8/10) **SIG_IMP** | `0.919x` (-8.8%, `p=0.0665`, 2/10) NOISE |
| `cost_units_alt` | **`1.451x`** (+31.1%, `W=0, p=0.0059`, 10/10) **SIG_IMP** | **`1.386x`** (+27.8%, `W=0, p=0.0011`, 14/14) **SIG_IMP** | `1.140x` (+12.3%, `p=0.1029`, 7/10) NOISE | **`1.734x`** (+42.3%, `p=0.0144`, 9/10) **SIG_IMP** | `0.934x` (-7.0%, `p=0.2213`, 4/10) NOISE |
| `llm_turns` | **`1.523x`** (+34.3%, `W=0, p=0.0058`, 10/10) **SIG_IMP** | **`1.500x`** (+33.3%, `W=0, p=0.0011`, 14/14) **SIG_IMP** | `1.386x` (+27.8%, `p=0.0661`, 7/10) NOISE\* | **`1.893x`** (+47.2%, `W=0, p=0.0059`, 10/10) **SIG_IMP** | `1.083x` (+7.7%, `p=0.6776`, 5/10) NOISE |
| `tool_calls` | **`1.627x`** (+38.6%, `W=0, p=0.0058`, 10/10) **SIG_IMP** | **`1.555x`** (+35.7%, `W=0, p=0.0011`, 14/14) **SIG_IMP** | `1.079x` (+7.3%, `p=0.3577`, 6/10) NOISE | **`2.000x`** (+50.0%, `W=0, p=0.0059`, 10/10) **SIG_IMP** | `0.858x` (-16.6%, `p=0.1127`, 3/10) NOISE |
| `tools_per_turn` | `0.999x` (-0.1%, `p=0.9188`) NOISE | `1.042x` (+4.2%, `p=0.7798`) NOISE | **`1.263x`** (+26.3%, `p=0.0178`, 8/10) **SIG_IMP** | `0.941x` (-5.9%, `p=0.2213`) NOISE | `1.292x` (+29.2%, `p=0.0249`, 8/10) NOISE |
| `uncached_input` | **`1.341x`** (+25.4%, `W=0, p=0.0059`, 10/10) **SIG_IMP** | **`1.224x`** (+18.3%, `W=0, p=0.0011`, 14/14) **SIG_IMP** | `1.331x` (+24.9%, `p=0.0665`, 7/10) NOISE | **`1.358x`** (+26.3%, `p=0.0144`, 9/10) **SIG_IMP** | `0.957x` (-4.5%, `p=0.2622`, 5/10) NOISE |
| `cache_read` | **`2.127x`** (+53.0%, `W=0, p=0.0059`, 10/10) **SIG_IMP** | **`2.074x`** (+51.8%, `W=0, p=0.0011`, 14/14) **SIG_IMP** | `1.492x` (+33.0%, `p=0.1263`, 7/10) NOISE\* | **`2.520x`** (+60.3%, `p=0.0080`, 9/10) **SIG_IMP** | `1.084x` (+7.8%, `p=0.9188`, 5/10) NOISE |
| `total_input` | **`1.980x`** (+49.5%, `W=0, p=0.0059`, 10/10) **SIG_IMP** | **`1.902x`** (+47.4%, `W=0, p=0.0011`, 14/14) **SIG_IMP** | `1.444x` (+30.8%, `p=0.1263`, 7/10) NOISE\* | **`2.420x`** (+58.7%, `p=0.0080`, 9/10) **SIG_IMP** | `1.054x` (+5.1%, `p=0.8385`, 5/10) NOISE |
| `output_tokens` | **`1.166x`** (+14.2%, `W=0, p=0.0059`, 10/10) **SIG_IMP** | **`1.160x`** (+13.8%, `p=0.0238`, 11/14) **SIG_IMP** | `0.956x` (-4.6%, `p=1.0000`, 4/10) NOISE | `1.299x` (+23.0%, `p=0.0665`, 7/10) NOISE | **`0.780x`** (-28.2%, `p=0.0144`, 2/10) **SIG_REG** |
| `wall_sec` | **`1.430x`** (+30.1%, `W=0, p=0.0059`, 10/10) **SIG_IMP** | **`1.296x`** (+22.8%, `p=0.0014`, 13/14) **SIG_IMP** | `1.076x` (+7.1%, `p=0.0415`, 8/10) NOISE | **`1.436x`** (+30.4%, `p=0.0191`, 8/10) **SIG_IMP** | `0.939x` (-6.5%, `p=0.4148`, 4/10) NOISE |
| `skill_loads` | **`1.619x`** (+38.2%, `W=0, p=0.0140`, 8/10) **SIG_IMP** | **`1.708x`** (+41.5%, `p=0.0037`, 11/14) **SIG_IMP** | n/a (`0 -> 45` avg) | `1.000x` (`p=0.5898`) NOISE | **`0.708x`** (-41.2%, `W=0, p=0.0120`, 0/10) **SIG_REG** |
| `>4 KB` outputs | **`2.226x`** (+55.1%, `W=0, p=0.0056`, 10/10) **SIG_IMP** | **`2.292x`** (+56.4%, `p=0.0010`, 14/14) **SIG_IMP** | sum `42 -> 51` avg | `1.667x` (+40.0%, `p=0.0207`, 7/10) NOISE | `1.000x` (`p=0.4951`, 4/10) NOISE |
| `pure_prod_loc` | `1.017x` (+1.7%, `p=0.2863`) NOISE | `1.004x` (+0.4%, `p=0.8138`) NOISE | `1.037x` (+3.6%, `p=0.1073`) NOISE | `1.002x` (+0.2%, `p=0.7223`) NOISE | **`0.856x`** (-16.8%, `W=0, p=0.0092`, 0/10) **SIG_REG** |
| `ast_mut_no_cext` | `0.997x` (-0.3%, `p=0.6750`) NOISE | `0.996x` (-0.4%, `p=0.4069`) NOISE | `0.983x` (-1.7%, `p=0.5294`) NOISE | `0.960x` (-4.0%, `p=0.5896`) NOISE | `1.000x` (+0.0%, `p=1.0000`) NOISE |

\* **Task-averaged sensitivity note (`v2` vs `baseline`):** On `k=1` alone (`n=10`) or pooled `n=14`, `llm_turns` (`1.333x` / `1.367x`), `cache_read` (`1.489x` / `1.621x`), and `total_input` (`1.448x` / `1.542x`) cleared the `compare_bench.py` bootstrap CI gate, but averaging `k=1+k=2` per distinct task (`n=10`) flips all three to `INDISTINGUISHABLE_FROM_NOISE` (largely due to `k=2` `unexpected_pivot_trap` where `v2` took `10` turns vs `baseline`'s `8`). Accordingly, `v2` vs `baseline` is framed strictly as **eliminating statistically significant skill overhead** with favorable directional medians, not claiming a statistically proven cost win over zero-skill `baseline`.

#### Idle-Mac 15-Round Interleaved ARM64 Performance H2H (Apple M1 Pro, Standardized `compare_bench.py` Paired Median Ratios)

- **`rust_systems` (`12,000` frames, canonical fixture `484.21 us`, `8/8` exact `i128` digest match, `0` clippy warnings):**
  - `k1_baseline` `7.08 us` (`68.77x`), `k1_superpowers` `8.04 us` (`60.53x`), **`k1_pde_v2_0_0` `8.50 us` (`56.97x`)**, `k1_pde_v1_0_0` `10.29 us` (`47.17x`), `k1_ponytail` `11.67 us` (`41.68x`); `k2`: `k2_v1` `8.33 us` (`58.14x`), `k2_baseline` `8.58 us` (`56.71x`), `k2_v2` `8.92 us` (`54.54x`).
  - Pairwise `compare_bench.py` (15 interleaved rounds): `k1_v2` vs `k1_v1` **`1.206x`** (`15/15`, `p=0.0007`, **SIG_IMP**); `k1_v2` vs `k1_ponytail` **`1.372x`** (`15/15`, `p=0.0007`, **SIG_IMP**); `k1_v2` vs `k1_baseline` **`0.829x`** (`1/15`, **SIG_REG**); `k1_v2` vs `k1_superpowers` **`0.946x`** (`1/15`, **SIG_REG**); `k2_v2` vs `k2_v1` **`0.934x`** (`0/15`, **SIG_REG**); `k2_v2` vs `k2_baseline` **`0.958x`** (`0/15`, **SIG_REG**).
  - *Open-loop timer quantization disclosure:* All 8 cells achieved `SIGNIFICANT_IMPROVEMENT` (`5.81x–9.34x`) on `bench_openloop`, but candidate p99 latencies (`0.125` / `0.167` / `0.208 us`) hit Apple Silicon's 24 MHz hardware timer quantum (`41.67 ns` = 3/4/5 ticks), explaining why `k2_v2` reported `9.34x` (`0.125 us`) while `k1_v2` reported `5.81x` (`0.208 us`) despite `k1_v2` being faster on the 12,000-frame batch (`8.50` vs `8.92 us`).
- **`systems_kernel` (`50,000` events × `500` active symbols, canonical fixture `340.24 ms`, exact equivalence):**
  - `baseline` `1.1548 ms` (`295.79x`, compiled a 974-LOC native C extension `_kernel_accel.so`, `0/24` Python AST kill), **`pde_v2_0_0` `3.7925 ms` (`89.80x`, #1 pure Python in 33 LOC, `13/13 = 100.0%` AST kill)**, `superpowers` `3.8574 ms` (`88.14x`, 45 LOC), `pde_v1_0_0` `3.9089 ms` (`87.07x`, 43 LOC), `ponytail` `3.9716 ms` (`85.86x`, 21 LOC, `80.0%` AST kill).
  - Pairwise `compare_bench.py`: `v2` vs `v1` **`1.032x`** (`15/15`, `p=0.0007`, **SIG_IMP**); `v2` vs `ponytail` **`1.047x`** (`15/15`, `p=0.0007`, **SIG_IMP**); `v2` vs `superpowers` `1.020x` (NOISE, `< 2%` floor); `v2` vs `baseline` **`0.304x`** (`0/15`, **SIG_REG** due to baseline's native C extension).

#### `k=1` vs `k=2` Stability Repeat & Execution Anomalies (Disclosed Openly)

Across the 4 high-variance tasks (`service_api`, `rust_systems`,
`ambiguous_spec_service`, `unexpected_pivot_trap`), per-task `k=1` vs `k=2`
cost spread was `4.8%–36.4%` for `pde_v2_0_0` (peak `36.4%` on
`unexpected_pivot_trap`: `6t / 178k` in `k1` vs `10t / 258k` in `k2`),
`4.4%–37.2%` for `pde_v1_0_0`, and `4.3%–32.6%` for `baseline`. On the 4 `k=2`
cells alone (`12` cells total), `pde_v2_0_0` outperformed both `pde_v1_0_0` and
`baseline` in aggregate (`67` vs `102` / `91` turns; `2.64M` vs `4.00M` / `4.02M`
`cost_units_std`; `2,713s` vs `3,628s` / `3,848s` wall time; `87.7%` vs `86.3%`
/ `85.1%` AST kill on the 3 Python `k=2` tasks).

Four execution anomalies occurred during the 62-cell run and are disclosed
verbatim: (1) four cells had clean fresh replacements after initial SSH/startup
stalls on untouched workspaces (`k1 superpowers rust_systems`, `k1 baseline
systems_review`, and `k2 pde_v1_0_0 / pde_v2_0_0 unexpected_pivot_trap`);
(2) one cell (`k1 ponytail systems_review`) required a single nudge after a
hung post-write SSH verification command; (3) on `k1 baseline systems_review`,
a host restart canceled the final status-reporting turn immediately after
`REVIEW.md` (`30,897 B`, `11/11` rubric) was written and SHA-256 verified on
disk, conservatively omitting ~1 closing turn from `baseline`'s telemetry; and
(4) `pure_prod_gzip` for `v2` vs `ponytail` was also `SIGNIFICANT_REGRESSION`
(`0.926x`) alongside `output_tokens` (`0.780x`), `pure_prod_loc` (`0.856x`),
and `skill_load_calls` (`0.708x`).

### Explicit `NOT VERIFIED` Ledger (Release 2.0.0)

- **Single model, single machine, single harness:** All 16 ablation cells, 64
  routing cases, and 62 H2H cells ran on one frontier model
  (`gemini-4-neon-xhigh`), one Apple M1 Pro ARM64 machine, and one harness.
  Behavior on smaller, flash-tier, open-weight, or alternate-vendor models and
  other agent harnesses remains `NOT VERIFIED`.
- **Single-trial routing & 6 of 10 H2H tasks (`k=1`):** While 4 high-variance
  H2H tasks ran `k=2` repeats (`24` cells), the remaining 6 tasks and the 64-case
  routing benchmark ran `k=1`.
- **Live host-IDE progressive disclosure:** Real automatic skill activation
  inside Antigravity, Codex, Claude Code, Cursor, and ChatGPT runtime loaders
  remains `NOT VERIFIED` beyond YAML frontmatter classification, manifest/hook
  unit tests, and local file installation readback.
- **Additional runtime/tooling boundaries:** Linux and Windows x86_64 live
  agentic benchmarks, C-level / Rust `cargo-mutants` mutation scoring, and
  remote GitHub Actions execution on the pushed `2.0.0` commit remain
  `NOT VERIFIED` until observed on GitHub Actions.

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
