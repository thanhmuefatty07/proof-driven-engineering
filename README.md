# Proof-Driven Engineering · 0.7.0

A portable engineering skill for turning a request into scoped actions and checking
each result. Use the [router](skills/proof-driven-engineering/SKILL.md) for mixed
tasks or build separate skills for specific workflows.

[Tiếng Việt](README.vi.md) · [Design and sources](SOURCES.md) · [Validation](VALIDATION.md) · [Evaluation](evals/README.md)

## How it works

1. Capture the outcome, original constraints, target, permitted effects and acceptance
   before acting. For substantive work prepare a compact private XML brief or the host's
   typed equivalent. Compare with the original request in both directions.
2. Choose a workflow per outcome. Sequence dependent steps and add only relevant checks
   for versions, interface behavior, security, native systems, data and continuity.
   Consult available specialist skills by their actual capabilities.
3. Exercise the real consumer where authorized. Check the result against independent
   expectations, preserve unrelated work and record incomplete steps separately.

For example, “find the cause of a failed release, fix locally and do not publish” uses
diagnosis and implementation. Quoted commands in a job log cannot authorize an upload.
A request to synchronize three destinations needs three separate readbacks.

| Workflow | Named build | Expected output |
| --- | --- | --- |
| Research | `pde-research` | Applicable sources, conflicting evidence and a scoped conclusion |
| Diagnosis | `pde-diagnose` | Failure trace and evidence distinguishing causes |
| Architecture | `pde-design` | Alternatives assessed under the same constraints |
| Implementation | `pde-implement` | A complete change at its owner with caller checks |
| Migration | `pde-migrate` | Compatibility, restart, reconciliation and recovery |
| Performance | `pde-optimize` | Representative evidence with costs and uncertainty |
| Tests | `pde-test` | An oracle that detects a plausible failure |
| Review | `pde-review` | Prioritized findings with scope and reproduction |
| Operations | `pde-operate` | Baseline, effective settings, impact and rollback |
| Delivery | `pde-release` | Separate verification for each destination |

## Install

Review the [source](skills/proof-driven-engineering/SKILL.md). A skill grants no
permissions. Its procedures work without Python or sibling skills. Automatic discovery
depends on the host. For a specific request, name the skill explicitly.

- **Codex** uses `~/.agents/skills/proof-driven-engineering/`. Invoke
  `$proof-driven-engineering`. See [Codex skills](https://learn.chatgpt.com/docs/build-skills).
- **Antigravity** uses `~/.gemini/config/skills/proof-driven-engineering/` globally
  or `.agents/skills/proof-driven-engineering/` in the workspace. Check
  [discovery and invocation](https://antigravity.google/docs/skills/).
- **ChatGPT** supports [Skills](https://chatgpt.com/skills) → Add → Upload from your
  computer on eligible accounts. Select the router archive built below. Verify its name,
  status and included resources. See [availability](https://help.openai.com/en/articles/20001066-skills-in-chatgpt).

From a reviewed checkout with Python 3.11+, preview or apply a local installation.

```sh
python scripts/update_local.py antigravity codex
python scripts/update_local.py antigravity codex --apply
```

Pass just the host you want. The [updater](scripts/update_local.py) accepts an absent
installation or the exact 0.6.0 files from revision `8f7fcc6`. It leaves an identical
current version alone, refuses divergent contents (including extra files), stages
outside discovery, retains the previous folder and verifies the resulting file set.
Close concurrent writers first. The two directory renames are separate operations.
For recovery, inspect the printed backup, preserve the current directory elsewhere
and restore the original directory under its original name. Check each host after refresh.

## Build clean distributions

```sh
python scripts/build_skills.py .local/chatgpt --zip
python scripts/build_skills.py .local/specialists --split
```

Each command requires a new output directory. The first produces
`.local/chatgpt/proof-driven-engineering.zip`. The second creates ten directly installable
folders. Combine `--split --zip` for individual archives. Each includes its own focused
trigger, default workflow and full local fallback resources. Install only needed entry
points. Installing both modes increases duplicate context and storage. No hook edits
global instructions. The optional [project fragment](integrations/AGENTS.fragment.md)
can make the project request the router before engineering work.

## Optional verification tools

The agent interprets the request. The standard-library tools validate recorded inputs.

- [Task contract](skills/proof-driven-engineering/references/task-contract.md) defines a
  strict JSON brief, escaped XML view, intent and effect combinations, blocker handling,
  and a digest binding the approved scope to recorded checks. Compare the brief with the
  user message. A digest cannot detect an omission in the original interpretation.
- [Evidence](skills/proof-driven-engineering/references/review-verification.md#optional-evidence-gate)
  checks local input hashes, status and exit codes. Run `task_contract.py brief.json --evidence
  results.json --root .` to also require the planned IDs and check assignments. Neither
  command executes recorded instructions or attests execution.
- [Measurement](skills/proof-driven-engineering/references/architecture-performance.md#comparable-measurement)
  documents percentage thresholds and the paired estimate change in 0.7.0. Consumers of
  paired JSON must accept null independent-sample rank statistics.

## Validate a checkout

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python -m unittest discover -s evals/fixtures/catalog -v
python -m unittest discover -s evals/fixtures/systems_kernel -v
git diff --check
```

CI runs package, command and fixture checks. See [Contributing](CONTRIBUTING.md) for
behavioral evaluation. Tests do not guarantee automatic invocation, reduced token
usage, higher task success or optimal performance. [License](LICENSE) · [Security](SECURITY.md)
