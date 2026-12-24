# Contributing

Change a decision rule only for a demonstrated failure or a missing concrete
requirement. Keep shared fused-turn triage, silent-reasoning, tactical-pivot,
and authority rules in the thin micro-kernel router
(`skills/proof-driven-engineering/SKILL.md`), domain procedures in the owning
specialist (`skills/pde-*/SKILL.md`, 16 specialists including `pde-check-skill`),
deterministic helpers in zero-dependency stdlib sidecars (`pde_recon.py`,
`pde_audit.py`, `pde_check_skill.py`), and deep reference material in each
specialist's `references/` folder (`<= 6,144 B` sliced with `Signals:` tags).
Keep frontmatter `description` trigger-only (`<= 130` chars per skill,
`<= 2,200` chars across all 17 auto-discoverable skills, starting with
`"Use when "`, explicit exclusions, zero workflow summaries), preserve LF line
endings and executable `100755` hook modes (`"shell": "bash"`), and avoid
accumulating rules from a single anecdote.

Run the deterministic validation checks in [README.md](README.md#validate-a-checkout),
including `scripts/build_skills.py --check --check-plugins` and
`benchmarks/harness.py --selftest` / `--validate-routing`. For instruction or
routing changes, exercise realistic behavioral or blinded routing prompts and
inspect the consuming agent's actual actions and artifacts. Tests that merely
grep prose do not prove instruction compliance. For CLI or harness changes, add
regressions that exercise real inputs and failure paths.

Use [the evaluation protocol](evals/README.md) and
[benchmark harness](benchmarks/README.md) for comparative claims. Report
regressions, noise-floor ties, and explicit `NOT VERIFIED` limits alongside
wins; keep raw traces, model transcripts, and local machine paths private in
ignored `.local/`. Never commit real credentials, user data, local paths, or
proprietary code. Submit small coherent diffs and preserve upstream attribution
in [SOURCES.md](SOURCES.md) when referencing material under a compatible license.
