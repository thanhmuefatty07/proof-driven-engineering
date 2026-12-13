---
name: pde-implement
description: Use when building features, applying an already-diagnosed bugfix, or refactoring production code paths and their callers. Do not use for investigating unknown root causes, read-only code review, schema migration rollouts, live system changes, or publishing releases.
license: MIT
metadata:
  version: "1.0.0"
---

# PDE / Disciplined Implementation & Refactoring

Deliver the smallest complete, caller-safe change that satisfies the contract and proves itself through the real built or installed consumer. Before editing, verify prerequisites: if a bug's root cause is unproven, route to `pde-diagnose`; if architecture or specs conflict, route to `pde-design`; if persistent data or wire formats must evolve across mixed clients, route to `pde-migrate`; if an unfamiliar library or API is required, ground it with `pde-research` first.

## Decision Tree

```text
Authorized to edit local workspace code (`authority_ceiling >= edit`)?
├── Root cause unproven OR spec ambiguous/contradictory?
│   └── STOP: invoke `pde-diagnose` or `pde-design` BEFORE touching production code.
├── Change alters persistent schema or public wire compatibility?
│   └── Route rollout through `pde-migrate` (preserve mixed-version readers/writers).
├── Ready to edit?
│   └── 1. Trace whole caller/consumer closure (callers, tests, fixtures, config, CLI, generated files)
│       2. Walk Reuse Ladder (existing code -> stdlib/native -> installed dep -> smallest complete diff)
│       3. Establish independent acceptance oracle BEFORE editing
│       4. Implement complete vertical slice at source of truth (zero comment clutter)
│       5. Leave focused check for non-trivial logic + exercise built/installed consumer
│       6. Audit full diff for regressions, stale consumers, and unintended edits.
```

## 1. Trace Whole-Caller & Consumer Closure Before Editing

Never edit a function, return shape, status enum, default value, or error type in isolation:
- **Trace one real execution path end-to-end:** Follow data from external entry point through domain logic, persistence, serialization, and downstream output or side effect.
- **Grep every connected consumer:** Locate every caller, test, fixture, config file, export table, CLI wrapper, and generated artifact referencing the changed symbol—even files not mentioned in the user's prompt.
- **Characterize baseline behavior:** For refactors or behavioral fixes, capture the current observable outputs, error types, ordering, aliasing, and resource lifetimes.
- **Protect unrelated user work:** Check working-tree state before editing and preserve all unrelated user modifications strictly intact.

## 2. The Reuse Ladder (Smallest Complete Change)

Choose the earliest rung that satisfies every requirement and edge case without introducing unneeded surface area:

| Rung | Question | Action |
| --- | --- | --- |
| 1. Omit | Does this feature, flag, option, or extension point need to exist? | Skip unrequested flexibility and speculative abstractions; note omitted scope in one line. |
| 2. Codebase | Does an existing helper, service, component, or pattern in this repo already solve it? | Reuse and match the surrounding codebase conventions. |
| 3. Platform | Does the standard library or runtime platform provide it cleanly? | Prefer stdlib/native unless the repository standardizes on an internal wrapper. |
| 4. Installed Dep | Does an already-installed, verified dependency cover it? | Reuse it; never add a new package for a small utility. |
| 5. Minimal Code | Must new code be written? | Write the clearest minimal implementation; prefer deletion over addition, and pick the edge-case-correct choice between equal-size implementations. |

**Non-negotiable preservation floor:** Minimalism NEVER excuses cutting input validation at trust boundaries, authorization/tenant checks, error handling that prevents data loss, accessibility, numerical/hardware calibration, or explicit user constraints. Moved or merged code retains all original safeguards.

## 3. Vertical Slices, Source of Truth & Failure Semantics

- **Complete vertical slice over stubs:** Build one working end-to-end slice rather than scattering disconnected placeholder functions or half-wired interfaces.
- **Edit the source of truth:** Never hand-patch generated artifacts when an owning schema, template, or generator exists; update the owner and regenerate cleanly.
- **Update callers atomically:** Update affected callers, fixtures, configs, and required public contract documentation in the same logical change so the tree is never left half-migrated.
- **Model operational edge cases on mutating paths:** Account for partial failure, cancellation, duplicate/reordered inputs, boundary values (empty, zero, precision/rounding, timezone), and deterministic resource cleanup (`close`/RAII/context managers).

## 4. Zero Comment Clutter Discipline

Keep code self-evident through clear names and direct structure:
- **Do not add** line-by-line narration comments, explanatory prose restating what code already does, `TODO`/`FIXME` litter, dead branches, or unused parameters.
- **Do preserve** license/legal headers, required public API/contract docstrings, and genuine non-obvious constraints—including an intentional bounded shortcut documented cleanly as `shortcut: <exact limit>, <condition to upgrade>`.

## 5. Focused Checks & Exercising the Real Consumer

Implementation without verification is unfinished:
- **Independent oracle first:** Establish an independently derived acceptance example before coding (for a bugfix, observe the intended behavioral failure before applying the fix). Never weaken or rewrite existing test assertions merely to make changed code pass.
- **Leave a focused check on non-trivial logic:** Any new non-trivial behavior—branching rules, parsers, money/numeric arithmetic, security/authorization guards, state transitions, or new scripts—must leave at least one crisp, discriminating test or assertion check in the owning suite (invoke `pde-test` for deep suite design or mutation auditing). Trivial mechanical edits need no redundant test boilerplate.
- **Exercise the built or installed consumer:** Library unit tests alone miss CLI flag parsing, serialization, packaging, module resolution, and runtime selection. Run the actual compiled binary, installed CLI, packaged entrypoint, or integration boundary and inspect warnings, exit codes, and real outputs.
- **Respect authority boundaries:** A local implementation fix (`effect: edit`) never authorizes pushing branches, publishing packages, or altering live environments (`pde-release` / `pde-operate`).

## Red Flags - Stop and Correct Discipline Failures

| Rationalization | Reality |
| --- | --- |
| "I only updated one status enum / helper; untouched callers don't need checking." | Untouched callers (`feed.py`, `cli.py`, serializers) silently break or mis-handle new states. Grep every caller first. |
| "I'll add a generic base class and config hooks so it's easy to extend later." | Unrequested abstractions double maintenance and bug surface. Follow the Reuse Ladder. |
| "This non-trivial branching logic is obvious, so skipping a check saves time." | Unchecked edge-case logic ships silent regressions. Leave at least one focused discriminating check. |
| "The existing test failed after my edit, so I'll adjust the test expectation to pass." | Changing expectations to match candidate output destroys the oracle. Verify whether the code or the spec changed. |
| "Unit tests are green, so the packaged CLI / built consumer works." | Unit tests bypass CLI parsing, packaging, and runtime paths. Exercise the actual built or installed consumer. |
| "I'll leave helpful comments explaining each step of the function." | Narration comments rot and clutter diffs. Keep only legal, public contract, or non-obvious invariant/shortcut comments. |

## Exit Oracle & `NOT VERIFIED` Ledger

Implementation is complete only when all items below hold:
1. Full diff reviewed against every source clause and exclusion—zero unrelated churn, dead abstractions, or broken untouched callers.
2. Owning tests, mandatory repository checks, and the real built/installed consumer pass with inspected exit codes and warnings.
3. At least **one plausible wrong implementation** that the executed checks would reject is named explicitly.
4. Remaining gaps are declared honestly as **`VERIFIED within scope`** vs **`NOT VERIFIED - <unexercised boundary or consumer and reason>`** (hand off final multi-requirement sign-off to `pde-verify`).
