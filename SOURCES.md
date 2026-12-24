# Research and Design Decisions

Initial review on 2026-10-07. Sources were selected for a concrete mechanism, inspectable
primary material, applicability, and evaluability. This is a scoped comparison,
not a ranking of the world's best skills. Popularity was used only for discovery.

| Primary source | Mechanism used in this project | Boundary |
| --- | --- | --- |
| [OpenAI skill documentation](https://learn.chatgpt.com/docs/build-skills) | Portable manifest, precise trigger, progressive loading, local discovery | Discovery is not guaranteed compliance |
| [OpenAI skill eval guidance](https://developers.openai.com/blog/eval-skills) | Observable outcome/process criteria and consuming-agent evaluation | Manifest tests alone cannot assess behavior |
| [OpenAI instruction/context guidance](https://developers.openai.com/blog/rethinking-skills-and-prompts-for-gpt-6-astra) | Compact scope and conditional references | More instruction text is not evidence of higher quality |
| [Superpowers debugging](https://github.com/obra/superpowers/blob/8ca22dba9a94f28898bbce59f2537ff4d87c747d/skills/systematic-debugging/SKILL.md) | Reproduction, causal investigation, discriminating experiments | Avoid rigid ritual for low-impact work or printing sensitive diagnostics |
| [Anthropic skill creator](https://github.com/anthropics/skills/blob/683bc88e56f3e09ba94f7055977f3d3aa499f202/skills/skill-creator/SKILL.md) | Realistic test prompts, independent execution, iterative evaluation | Host-specific tools/procedures are not copied |
| [Trail of Bits differential review](https://github.com/trailofbits/skills/blob/82fe8226252622fa807643bdca1710901198553a/plugins/differential-review/skills/differential-review/SKILL.md) | Risk, callers, contract impact, concrete adversarial findings | No mandatory public audit dump or automatic high severity |
| [Trail of Bits sharp edges](https://github.com/trailofbits/skills/blob/82fe8226252622fa807643bdca1710901198553a/plugins/sharp-edges/skills/sharp-edges/SKILL.md) | Misuse-resistant defaults and boundary invariants | Do not force incompatible migrations without a safe path |
| [Vercel performance skills](https://github.com/vercel-labs/agent-skills/blob/063bee94c3f4df8453406c830b0a7df0f2860278/skills/react-best-practices/SKILL.md) | Prioritize high-impact costs before small instruction-level changes | React-specific recommendations remain domain-specific |
| [OWASP ASVS](https://owasp.org/projects/asvs) | Applicable security requirements become explicit controls/tests | No implied ASVS certification; record versions for conformance claims |
| [NIST SSDF](https://csrc.nist.gov/projects/ssdf) | Secure development and response grounded in risk and outcomes | This skill is not an organizational compliance program |
| [USENIX package-hallucination research, authors' summary](https://www.usenix.org/publications/loginonline/we-have-package-you-comprehensive-analysis-package-hallucinations-code) | Explicit checks against invented dependency names and their supply-chain consequences | Historical model observations do not predict this skill's failure rate |
| [PyPA distribution/import distinction](https://packaging.python.org/en/latest/discussions/distribution-package-vs-import-package/) | Verify installation-name to import-name mapping; do not install by guessed import | Python naming rules are not imposed on other ecosystems |
| [pip secure installs](https://pip.pypa.io/en/stable/topics/secure-installs/) | Inspect execution/integrity risks before installation; preserve approved hash controls | Artifact integrity does not prove benign behavior; flags depend on the actual tool version |
| [pip index-source warning](https://pip.pypa.io/en/stable/cli/pip_install/#cmdoption-extra-index-url) | Treat private/public index substitution as a dependency-confusion boundary | No automatic registry rewrites |
| [npm lockfile reference, v11](https://docs.npmjs.com/cli/v11/configuring-npm/package-lock-json/) | Check resolved artifact identity, version, integrity, and installation-script metadata | npm-specific fields require the matching CLI/lockfile format |
| [Python hashlib reference, 3.11](https://docs.python.org/3.11/library/hashlib.html) | Version-matched API and digest behavior for the synthetic grounding eval | The local runtime must still be inspected; later patch-level docs are not exact-binary evidence |
| [Google Testing Blog: Keep Tests Focused (2018)](https://testing.googleblog.com/2018/06/testing-on-toilet-keep-tests-focused.html) | Give each independently failing scenario a clear assertion and name | Multi-step integration journeys can still form one scenario |

## Workflow routing and evidence in 0.7.0

Reviewed 2026-12-12. These mechanisms informed the design. No upstream skill
text, hooks or benchmark results are bundled. Comparisons here concern scope
and failure modes. No model or workflow ranking was measured.

| Primary material | Decision | What still needs checking |
| --- | --- | --- |
| [Ponytail](https://github.com/DietrichGebert/ponytail/blob/4b36f09c2754e7663f93afe1ee8b79b684e59356/skills/ponytail/SKILL.md) | Look for an existing capability, cover affected consumers, keep the smallest sufficient change | A shorter patch can miss migration, verification or resource costs |
| [Superpowers routing](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/using-superpowers/SKILL.md) and [verification](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/verification-before-completion/SKILL.md) | Select a process by intent first and inspect completion evidence per result | Avoid forcing a full lifecycle on a question, duplicate controllers or implied permission to delegate |
| [Agent Skills format](https://agentskills.io/specification) and [description evaluation](https://agentskills.io/skill-creation/optimizing-descriptions) | One portable router, focused guides, optional independently named builds | Test implicit discovery separately from explicit invocation. Split builds increase metadata and disk usage |
| [OpenAI prompt engineering](https://developers.openai.com/api/docs/guides/prompt-engineering) and [Python XML serialization](https://docs.python.org/3.11/library/xml.etree.elementtree.html) | Keep task fields typed, render escaped XML from one source and reconcile with trusted turns | XML separates data but cannot identify intent, enforce authority, recover omissions or prevent injection on its own |
| [Agent Skills evaluation](https://agentskills.io/skill-creation/evaluating-skills) | Fresh contexts, real artifacts, independent oracles and retained failure cases | Paired held-out trials with controlled costs are required before a comparative claim |
| [Rust ordering](https://doc.rust-lang.org/std/sync/atomic/enum.Ordering.html) and [Crossbeam CachePadded](https://docs.rs/crossbeam-utils/latest/crossbeam_utils/struct.CachePadded.html) | Separate payload synchronization from performance and measure target-specific alignment | A 128-byte default in one implementation is a heuristic |
| [SciPy Mann–Whitney U](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.mannwhitneyu.html) | Withhold the independent-sample test on paired records | The comparator cannot infer pairing, independence or a representative workload |
| [ChatGPT Skills](https://help.openai.com/en/articles/20001066-skills-in-chatgpt), [Antigravity](https://antigravity.google/docs/skills/) and [Codex](https://learn.chatgpt.com/docs/build-skills) | Use host-specific discovery and verify each target separately | A local copy cannot establish activation in another product |

## Chosen approach

The 0.4.0 test lifecycle sources below were reviewed on 2026-10-16. The update uses the official
[pytest temporary-directory guide](https://docs.pytest.org/en/stable/how-to/tmp_path.html)
and [fixture teardown guide](https://docs.pytest.org/en/stable/how-to/fixtures.html#teardown-cleanup-aka-fixture-finalization).
They inform ownership, retention and teardown decisions, including the danger of
reusing an explicit base temporary directory. Actual runner versions and cleanup
behavior must still be verified. Mutation guidance reviewed for 0.4.2 treats
mutation runs as targeted sensitivity checks, not stand-alone acceptance scores;
mutants that are equivalent, redundant, or disconnected from observable behavior
must not drive brittle test additions. The sources describe practical heuristics,
not guarantees that agents will follow them. The
[official Codex instruction guide](https://developers.openai.com/codex/guides/agents-md)
informs optional host integration; editing a skill does not itself change global
instructions or enforce a filesystem quota.

Keep one performance-first engineering workflow with specialized references.
Performance is optimized among candidates that preserve required correctness,
security, compatibility, and resources. Complexity is allowed when its benefit
is demonstrated; it is never the objective itself. A per-line aesthetic cannot
substitute for the behavior and cost of the complete path.

A broad always-loaded constitution was considered but would repeat host/project
policies and unrelated details. A bundle of many mandatory skills was considered
but would depend on host discovery and add conflicting process rules. This
project instead keeps one portable entry point, optional mechanical evidence
validation, and explicit project integration.

## Outcome and execution policy, 0.5.0

Reviewed on 2026-10-18 using Exa discovery followed by the primary pages below
and the OpenAI skill-evaluation source already listed above. These are decision
inputs, not copied instructions or comparative skill scores.

| Primary source | Applied mechanism | Boundary |
| --- | --- | --- |
| [SEI software architecture](https://www.sei.cmu.edu/software-architecture/) | Relate system structure and quality attributes to the user's outcome before implementation | Use a task-sized system model, not a mandatory heavyweight architecture exercise |
| [Google code review standard](https://google.github.io/eng-practices/review/reviewer/standard.html) | Evidence over preferences; resolve review deadlock rather than pursue unattainable perfection | Google does not prescribe this skill's three-round cap |
| [Google review scope](https://google.github.io/eng-practices/review/reviewer/looking-for.html) | Inspect design, behavior, concurrency and whether test assertions reject broken code | A checklist or clean scan alone is not correctness evidence |
| [Anthropic effective agents](https://www.anthropic.com/engineering/building-effective-agents) | Match decomposition and tools to the task; use environmental feedback and stopping criteria | The engineering patterns are not evidence for current SDK flags, host permissions, or automatic performance gains |
| [Google mutation testing](https://testing.googleblog.com/2021/04/mutation-testing.html) | Challenge material assertions with relevant wrong behavior rather than generate redundant mutants | No mandatory mutation-score target or exhaustive mutant matrix |
| [Google test fidelity](https://testing.googleblog.com/2024/02/increase-test-fidelity-by-avoiding-mocks.html) | Prefer the smallest real boundary that supports the claim; disclose substitutes | This does not authorize production calls or prohibit controlled failure doubles |

The maximum of three coordinated review rounds and the default prohibition on
generated explanatory code comments are explicit user policy choices, not claims
that these sources require them. Required legal/functional/contract content and
higher-priority instructions remain intact. Exhausted review budgets with
unresolved blockers require handoff, not approval. Existing local 0.4.5 guidance
on test portfolios, runtime selection, targeted mutation, and evidence authenticity
is retained. The update makes no claim of globally optimal lines, exhaustive
diagnosis, or guaranteed model compliance.

## Empirical research and reasoning upgrade sources

The following primary sources inform the research-backed upgrade across planning,
hypothesis-driven debugging, self-verification, dependency grounding, mutation testing,
performance triage, security mediation, and context preservation.

| Primary source | Applied mechanism | Boundary |
| --- | --- | --- |
| [Language Agent Tree Search (LATS)](https://arxiv.org/abs/2310.04406) | Tree-search planning with deliberate backtracking and external environment value functions | The paper does not prescribe a retry count or authorize resetting a working tree |
| [Limits of Intrinsic Self-Correction in LLMs](https://arxiv.org/abs/2310.01798) | Require extrinsic execution feedback (compilers, test runners, linters); prohibit purely introspective verbal self-correction | External feedback availability depends on tooling; unavailable checks remain NOT VERIFIED |
| [Reflexion: Verbal Reinforcement Learning](https://arxiv.org/abs/2303.11366) | Verbal reflection over concrete external execution failures stored in task memory to prevent cyclic errors | Reflections must cite observable tool receipts, not internal confidence |
| [Agentless: Hierarchical Localization](https://arxiv.org/abs/2407.01489) | Hierarchical localization pipeline (Repo -> File -> Function -> Invariant) before code modification | Does not eliminate the need for cross-component integration verification |
| [Why Programs Fail: Systematic Debugging](https://www.whyprogramsfail.com/) | Infection chain discipline (Defect -> Infection -> Failure) and minimal delta reproducer | A minimal reproducer does not prove absence of other defect modes |
| [Chain-of-Verification (CoVe)](https://arxiv.org/abs/2309.11495) | Factored verification: generate independent, isolated verification questions to challenge confirmation bias | Independent questions must target authoritative docs/runtime, not recursive model queries |
| [CRITIC: Tool-Interactive Critiquing](https://arxiv.org/abs/2305.11738) | External tool-interactive validation of intermediate agent outputs | Tool execution must remain bounded within authorized scratch environments |
| [USENIX Security: Package Hallucinations](https://www.usenix.org/conference/usenixsecurity25/presentation/spracklen) | Defense against package hallucination and slopsquatting via strict identity-surface-probe verification | Local inspection cannot attest to external package repository integrity |
| [Empirical Mutation Testing (Just et al., FSE 2014)](https://homes.cs.washington.edu/~mernst/pubs/mutation-testing-fse2014.pdf) | Targeted mutation as an oracle sensitivity check; explicit tests for semantic faults missed by simple mutants | Mutation testing is not an exhaustive substitute for domain-specific contract testing |
| [Google Mutation Testing (Petrovic & Ivankovic, ICSE 2018)](https://testing.googleblog.com/2021/04/mutation-testing.html) | AST-delta scoped mutants to prevent mutant explosion and equivalent mutant fatigue | Scoping must still exercise the complete modified contract boundary |
| [Industrial TDD Defect Study (Nagappan et al., EMSE 2008)](https://www.microsoft.com/en-us/research/publication/realizing-quality-improvement-through-test-driven-development-results-and-experiences-of-four-industrial-teams/) | Define independent acceptance oracles before implementation to drive defect density reduction | Upfront test authoring effort must be scaled to change consequence |
| [Brendan Gregg: Systems Performance & USE Method](https://www.brendangregg.com/usemethod.html) | Resource-oriented performance triage (Utilization, Saturation, Errors) before instruction tuning | Checklist triage does not replace application-level latency profile analysis |
| [Saltzer & Schroeder: Information Protection (IEEE 1975)](https://ieeexplore.ieee.org/document/1451869) | Complete mediation and fail-safe defaults applied to authorization, caches, and async jobs | Formal models do not guarantee bug-free implementation of the security controls |
| [Lost in the Middle (Liu et al., TACL 2024)](https://arxiv.org/abs/2307.03172) | Working context boundary pinning and raw log isolation to prevent attention degradation in long tasks | State pinning requires active discipline; compaction must not discard active constraints |

## Extreme systems performance engineering sources (0.6.0)

Reviewed on 2026-11-23. These primary systems engineering papers, manuals, and
architecture references ground `references/systems-performance.md` and
`scripts/compare_bench.py` across microarchitecture, memory hierarchy, lock-free
memory models, SIMD/vectorization, high-performance I/O, and statistical
measurement.

| Primary source | Applied mechanism | Boundary |
| --- | --- | --- |
| [Yasin: Top-Down Microarchitecture Analysis Method (ISPASS 2014)](https://doi.org/10.1109/ISPASS.2014.6844459) | Classify CPU hot-path stalls into Frontend, Bad Speculation, Memory Bound, and Core Bound via PMU counters before tuning | Counter availability varies by CPU vendor, virtualization layer, and host permissions |
| [Drepper: What Every Programmer Should Know About Memory (2007)](https://www.akkadia.org/drepper/cpumemory.pdf) | Cache hierarchy, SoA/hot-cold locality, cache-line alignment, TLB/huge pages, prefetching, non-temporal stores, and NUMA placement | Exact cache sizes, latencies, and prefetcher rules must be verified on the target CPU |
| [Boehm & Adve: Foundations of the C++ Concurrency Memory Model (PLDI 2008)](https://doi.org/10.1145/1375581.1375591) | Data-race-free semantics (zero benign races), formal Acquire/Release happens-before proofs, and weak memory model soundness | Language-level proofs still require empirical testing under Miri/Loom/TSan/weak-memory targets |
| [Mytkowicz et al.: Producing Wrong Data Without Doing Anything Obviously Wrong (ASPLOS 2009)](https://doi.org/10.1145/1508244.1508275) | Control and disclose measurement bias (pinning, governor, flags, memory/link layout sensitivity, interleaved A-B runs, nonparametric CI) | Eliminating every environmental confounder is infeasible on shared or virtualized hosts; disclose limits |
| [Gil Tene: HdrHistogram & Coordinated Omission](https://github.com/HdrHistogram/HdrHistogram) | Open-loop scheduled-arrival latency measurement (`t_sched`), offered vs achieved load, and checks for sampling distortion | Open-loop generators must still match realistic workload distributions and burst profiles |
| [Gunther: Universal Scalability Law (arXiv:0808.1431)](https://arxiv.org/abs/0808.1431) | Multi-core scaling sweeps capturing serialization (`alpha`) and cache-coherency crosstalk (`beta`) to detect retrograde scaling | Analytical model fits require measured multi-core samples on the target machine |
| [McKenney: Is Parallel Programming Hard, And, If So, What Can You Do About It?](https://www.kernel.org/pub/linux/kernel/people/paulmck/perfbook/perfbook.html) | Contention-elimination hierarchy, shared-nothing partitioning, RCU/EBR/hazard-pointer reclamation, and memory barrier discipline | Lock-free complexity is justified only when profiling shows contention on a real bottleneck |
| [Langdale & Lemire: Parsing Gigabytes of JSON per Second (VLDB Journal 2019)](https://doi.org/10.1007/s00778-019-00578-5) | SIMD/SWAR branchless structural parsing, runtime ISA dispatch, and scalar fallback with differential correctness verification | SIMD gains depend on ISA support, data width, and avoiding frequency throttling or page-boundary OOB |
| [Boncz, Zukowski & Nes: MonetDB/X100 Hyper-Pipelining Query Execution (CIDR 2005)](http://cidrdb.org/cidr2005/papers/P19.pdf) | Columnar L1/L2-sized batch vectorized execution amortizing virtual dispatch, branches, and synchronization | Batch sizing must respect tail-latency budgets on low-latency streaming pipelines |
| [Axboe: Efficient IO with io_uring (2019)](https://kernel.dk/io_uring.pdf) | Batched async submission/completion rings, registered buffers, and syscall amortization | Linux-specific kernel interface; requires kernel version/seccomp verification and portability fallbacks |
| [Bakhvalov: Performance Analysis and Tuning on Modern CPUs](https://book.easyperf.net/perf_book) | Practical `perf`, `perf c2c`, `llvm-mca`, optimization remarks, branch/ILP tuning, and compiler/PGO/BOLT verification | Microarchitectural tuning applies only to measured hot paths after algorithmic/layout tiers |
| [Agner Fog: Software Optimization Resources](https://www.agner.org/optimize/) | Execution port throughput/latency, dependency-chain breaking, calling/aliasing costs, and instruction-level trade-offs | Instruction tables are CPU-microarchitecture specific; verify with generated assembly and profiling |
| [TigerBeetle: TIGER_STYLE Engineering Discipline](https://github.com/tigerbeetle/tigerbeetle/blob/main/docs/TIGER_STYLE.md) | Upfront static memory allocation, explicit resource bounds, zero-ambiguity invariants, and deterministic simulation testing | Static allocation applies to bounded systems workloads; adapt bounds explicitly for dynamic workloads |

## Compiled Skill OS, Contract Representation, and Benchmarks in 1.0.0

Reviewed on 2026-12-13. These primary empirical papers, specifications,
statistical references, and our internal Phase 1 ablation guided the 1.0.0
compilation into a thin router plus 15 orthogonal first-class specialist skills,
the Arm D Hybrid Markdown + XML spotlighting contract, and the non-toy ARM64
evaluation harness. No upstream skill prose, hooks, or benchmark transcripts are
copied into this repository.

| Primary source | Applied mechanism in 1.0.0 | Boundary |
| --- | --- | --- |
| [SkillsBench (arXiv:2602.12670)](https://arxiv.org/abs/2602.12670) | Keep curated procedural skills concise and cap per-wave loading at 1–3 focused skills rather than loading monolithic documentation dumps | Curated-skill benefits depend on task-skill match and model tier; self-generated or bloated skills can regress results |
| [SWE-Skills-Bench (arXiv:2603.15401)](https://arxiv.org/abs/2603.15401) | Evaluate skills on pinned multi-file repositories with paired with-vs-without runs and executable hidden test oracles rather than prose audits | Real-repo gains are narrow and domain-specific; frontier models can saturate binary pass rates and expose overhead regressions |
| [StruQ (Chen et al., arXiv:2402.06363)](https://arxiv.org/abs/2402.06363) and [Spotlighting (Hines et al., arXiv:2403.14720)](https://arxiv.org/abs/2403.14720) | Structurally delimit untrusted logs, notes, tickets, and tool outputs inside `<untrusted_data source="..." trust="untrusted">` blocks while keeping user authority separate | Prompt-level structural separation reduces indirect prompt injection risk but is not an OS/sandbox security boundary |
| [Agent Skills specification](https://agentskills.io/specification) and [description optimization](https://agentskills.io/skill-creation/optimizing-descriptions) | Portable 16-skill `SKILL.md` layout, progressive disclosure, strict trigger-only frontmatter (`<= 350` chars, `"Use when "`, explicit exclusions), and blinded frontmatter-only routing evaluation | Frontmatter classification tests do not measure live IDE auto-loader activation across host products |
| [Superpowers (v7.1 SDO & bulletproofing)](https://github.com/obra/superpowers) | Skill Description Optimization (trigger-only frontmatter, zero workflow summaries), compact decision trees, and rationalization-resistance "Red Flags" tables across all 15 specialists | Rationalization tables guide model behavior but do not mechanically enforce compliance; upstream prose is not copied |
| [Ponytail (v5.4 Reuse Ladder & agentic bench)](https://github.com/DietrichGebert/ponytail) | Reuse-before-rewrite discipline inside `pde-implement` (prefer existing helpers/stdlib before new abstractions) and paired multi-arm live agentic benchmarking against a no-skill baseline | Compact code must still preserve compatibility, security boundaries, and verification coverage; upstream prose is not copied |
| [SciPy wilcoxon](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.wilcoxon.html) and [SciPy binomtest](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.binomtest.html) | Paired Wilcoxon signed-rank testing on matched samples and exact two-sided binomial sign tests for multi-task `--suite` aggregation inside `compare_bench.py` (stdlib implementation) | Nonparametric tests remain power-limited at small `n` (`n=6` requires 6/6 agreement for exact sign `p < 0.05`); never pool collinear metrics for inference |
| Internal Phase 1 4-arm ablation ([VALIDATION.md](VALIDATION.md)) | Empirical selection of Arm D (Hybrid Markdown Contract + XML strictly for `<untrusted_data>` spotlighting) over full-XML Arm C (`-35.96%` chars, `-33.33%` rx tokens, `-15.96%` wall time, `0/12` authority creep), plus `fast-path` triage and explicit `local-verify` vs `operate` effect separation | Single frontier model (`n=12` pre-execution plans, `k=1`); safety separation on C10 rests on `n=1/12` and smaller models remain `NOT VERIFIED` |

## Fused-Turn Micro-Kernel Architecture & Real-Cost Telemetry in 2.0.0

Reviewed on 2026-12-13–14. These primary studies on prompt/skill compression,
prompt-caching economics, bounded context hygiene, and our internal 16-cell
architectural ablation guided the 2.0.0 transition to the Fused-Turn
Micro-Kernel Skill OS and `benchmarks/telemetry.py` dual-pricing measurement.
No upstream skill text, hooks, or benchmark transcripts are copied into this
repository.

| Primary source | Applied mechanism in 2.0.0 | Boundary |
| --- | --- | --- |
| [SkillReducer / Skill Compression literature (arXiv:2603.29919)](https://arxiv.org/abs/2603.29919) | Compress always-loaded discovery metadata (`-46.55%` chars) and specialist `SKILL.md` bodies (`-63.21%` bytes) into concise telegraphic imperative kernels while isolating deep references on demand | Over-compression into symbolic notation can harm ambiguity handling and increase uncached token burn (falsified in our Phase 1 ablation) |
| Cache-aware LLM pricing economics ([Anthropic prompt caching](https://docs.anthropic.com/en/docs/build-with-claude/prompt-caching), [OpenAI prompt caching](https://platform.openai.com/docs/guides/prompt-caching), [Google Gemini context caching](https://ai.google.dev/gemini-api/docs/caching)) | Separate `uncached_input_tokens`, `cache_read_tokens`, and `output_tokens` in `benchmarks/telemetry.py`, scoring both standard (`1 : 0.1 : 4`) and cache-conservative (`1 : 0.25 : 5`) dual cost models rather than conflating raw character counts with API cost | Provider cache TTLs, minimum prefix lengths, and output-to-input pricing multipliers vary by vendor and model generation |
| [Context Folding & Bounded Observation Hygiene (arXiv:2510.11967)](https://arxiv.org/abs/2510.11967) | Bound tool outputs (`<= 4 KB` snippets, targeted `grep`/slices over multi-thousand-line CI logs), keep internal pins silent, and minimize per-turn context inflation across multi-step trajectories | Bounded previews can miss distant lines unless paired with explicit targeted search patterns and full-file checks on edited code |
| [Multi-Turn Agent Failure Modes & Tactical Pivoting (LATS / Reflexion)](https://arxiv.org/abs/2310.04406) | Replace blind command retry loops with a 1-step root-cause classification and immediate tactical pivot rule inside Layer-0 and `pde-diagnose` | Verbal pivot discipline reduces cyclic retries empirically but cannot mechanically prevent stochastic detours on every task |
| Internal 2.0.0 Phase 1 4-arm ablation ([VALIDATION.md](VALIDATION.md)) | Empirically selected `cand_b_fused_imp` (telegraphic imperative Fused-Turn kernel; `SIGNIFICANT_IMPROVEMENT` on `llm_turns`, `tool_calls`, `total_input_tokens`, and `uncached_input_tokens` vs `1.0.0`) and rejected symbolic state-machine DSL (`cand_c_fused_dsl`, which regressed uncached input `+13.5%` and chatter `+177.6%`) | Single frontier model (`n=4` non-toy tasks, `k=1` per cell); validated at larger scale in Phase 4B (`62` cells across `10` tasks × `5` arms + `k=2` repeats) |

## Multi-Model Deterministic Skill OS, Sidecars & Clean-Room Security Comparators (3.0.0)

Reviewed on 2026-12-23–24. Release `3.0.0` adds three zero-dependency Python
3.11+ stdlib deterministic sidecars (`pde_recon.py`, `pde_audit.py`,
`pde_check_skill.py`), the `pde-check-skill` specialist (17 auto-discoverable
concise SDO skills), compressed `Signals:`-tagged cold `references/*.md`, sound
lifecycle hooks (`"shell": "bash"` across `SessionStart`, `PreCompact`,
`PreToolUse`, `PostToolUse`, `PostToolUseFailure`), and a 3-model × 5-lane
empirical benchmark suite (`gemini-4-neon-xhigh`, `gemini-helium-xhigh`,
`glimmer-1.5-uncensored` at untouched `xhigh` effort).

**Clean-room MIT policy:** Every skill instruction, reference file, sidecar
script, hook, and fixture in this repository is independently written under
MIT. Zero prose, code, prompts, or templates are copied from any upstream
benchmark comparator listed below.

| Source / Comparator | License / Origin | Role in `3.0.0` | Boundary |
| --- | --- | --- | --- |
| ASD-STE100 plain-imperative style | Simplified Technical English standard | Plain short imperative wording inside `SKILL.md` bodies (selected empirically in Phase 1 `dev` ablation over `v2.0.0` shorthand) | Guides clarity; does not guarantee compliance |
| [`Claude-BugHunter`](https://github.com/elementalsouls/Claude-BugHunter) | MIT + CC BY 4.0 (external comparator) | Read-only Lane 3 false-positive bug-hunt benchmark baseline (`~/pde-lab/baselines/`, excluded from repo) | Zero upstream prose/code copied |
| [`cloudflare/security-audit-skill`](https://github.com/cloudflare/security-audit-skill) | MIT (external comparator) | Read-only Lane 2 multi-language CVE diff-audit benchmark baseline | Zero upstream prose/code copied |
| [`openai/codex-security`](https://github.com/openai/codex-security) | Apache-2.0 (external comparator) | Read-only Lane 2 & Lane 4 security benchmark baseline | Zero upstream prose/code copied |
| [`trailofbits/skills`](https://github.com/trailofbits/skills) | Apache-2.0 / CC BY-SA (external comparator) | Read-only Lane 2 Core-4 benchmark baseline | Zero upstream prose/code copied |
| [`karpathy-skills`](https://github.com/forrestchang/andrej-karpathy-skills), [`caveman`](https://github.com/JuliusBrussee/caveman), [`Superpowers`](https://github.com/obra/superpowers), [`Ponytail`](https://github.com/DietrichGebert/ponytail) | Upstream licenses (external comparators) | Read-only Lane 1 coding & AST mutation benchmark baselines | Zero upstream prose/code copied |
| Internal `3.0.0` Phase 1 `dev` ablation & Phase 4 `test` H2H ([VALIDATION.md](VALIDATION.md)) | Original measurements (`n=1` `k=1` per model × task) | Selected plain-imperative wording, sidecars, sound hooks, and **empirically rejected `disable-model-invocation: true`** after Lane 5 showed Neon `84.4%` / Helium `62.5%` regression vs `rc2` 17-auto `96.9%` / `96.9%` | Pre-fix `rc1` runs are preserved transparently alongside `rc2` |

## Attribution and licensing

This project uses independently written instructions and original synthetic
fixtures. Referenced upstream text/code has not been copied into the distribution.
Links preserve provenance; upstream materials retain their respective licenses,
including share-alike terms where applicable. MIT applies to original content in
this repository, not to linked upstream repositories or standards. Incorporating
upstream text/code in a future contribution requires a separate license review.
