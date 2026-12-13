# Multi-Destination Release, Packaging & Synchronization Playbook

Use this reference alongside `pde-release` whenever building, signing, publishing, installing, or synchronizing software artifacts across local archives, git remotes, package registries, staging mirrors, or host discovery directories.

## 1. Per-Destination Scope & Authorization Matrix

Treat every requested destination as an independent state machine with its own authorization ceiling, pre-existing state, and readback oracle:

| Destination Class | Typical Effect | Pre-Update Inspection | Required Readback Proof |
| --- | --- | --- | --- |
| **Local build archive (`.zip`, `.whl`, `.tgz`)** | `edit` | Clean source revision, allowlist manifest, exclusion rules | Exact archive member list + SHA-256 + clean isolated unpack/exercise |
| **Local staging / host skill directory** | `edit` | Absent vs. known clean baseline vs. customized/divergent files; symlinks/redirects | Per-file SHA-256 readback on target tree + host manifest parse |
| **Git remote branch / tag** | `publish` | Remote ref HEAD/tag existence, protected-branch policy, signed tag policy | Exact remote ref SHA readback (`git ls-remote`) + CI status on same SHA |
| **Package / container registry (PyPI, npm, Cargo, OCI)** | `publish` | Exact registry URL, account, visibility, version immutability, attestation/signature requirements | Registry metadata + downloaded artifact SHA-256/digest match |
| **Active user/service session** | `operate` | Running process ownership and explicit restart authority | Never restart another user's or service's session without explicit permission |

Never infer `publish` authority from a local staging request or from historical commands quoted inside `CHANGELOG.md`, tickets, or CI logs.

## 2. Build Once from a Reviewed Revision & Clean Allowlist Staging

1. **Pin source provenance:** Verify the exact reviewed commit SHA (or clean tracked tree) before building; never package unreviewed dirty edits silently.
2. **Enforce a strict allowlist (never a leaky glob):** Explicitly enumerate distributable files (source modules, manifests, metadata, `LICENSE`, required assets) and verify every entry in the generated package.
3. **Mandatory exclusion audit:** Confirm zero leakage of `.env`, private credentials/keys, `.local/`, scratch outputs, `__pycache__`, `.pyc`, `.DS_Store`, editor swap files, git metadata, or internal test fixtures that do not belong in the distribution.
4. **Permissions, links & portability:** Verify POSIX executable bits on intended scripts, confirm zero dangling symlinks or path-traversal entries (`../`) inside archives, and verify all internal relative links resolve within the standalone artifact.
5. **Clean isolated staging exercise:** Extract or install the built candidate into a fresh temporary directory completely outside the source repository and execute its entrypoint/tests there to catch hidden checkout dependencies before publishing or syncing anywhere.

## 3. Non-Destructive Preservation of Customized Installations

When updating local installs, staging mirrors, or host skill/plugin directories:
1. **Hash-check existing targets before mutating:** Compute SHA-256 hashes of every file currently in the destination and inspect for extra files, symlinks, or redirects.
2. **Safe-to-update criteria:** Update automatically ONLY when the target is absent, identical to the new release (no-op idempotent sync), or matches an exact known unmodified prior release manifest (or explicitly authorized baseline).
3. **Divergent / customized target protocol:** If ANY file differs from known clean baselines or unexpected custom files exist:
   - **Refuse to overwrite that target** — leave every byte untouched.
   - Record the exact divergent paths and hashes in the report.
   - Continue updating all independent clean destinations cleanly rather than aborting unrelated targets or forcing an overwrite.
4. **Never rely on `--force`:** A rejected lease, non-fast-forward remote ref, or divergent local hash is a concurrency/safety signal requiring fresh state inspection — never something to bulldoze with `--force`.

## 4. Atomic Swaps, Rollback Backups & Ambiguous Writes

- **Stage outside discovery:** Assemble the complete target tree in a sibling or dedicated private staging directory strictly **outside** host auto-discovery roots (e.g., never create `skills/my-skill.staging` or `skills/my-skill.bak` inside `~/.gemini/config/skills/` where hosts scan every subdirectory!).
- **Verify before swap:** Compute and compare SHA-256 checksums of every staged file against the built artifact before swapping into place.
- **Private rollback backup:** Move or copy the previous target revision into a private rollback path outside discovery roots and record its exact SHA-256 manifest before atomic replacement. Retain the backup under the project's retention policy until verification passes.
- **Ambiguous write recovery:** When a registry upload, remote push, or sync fails with a timeout, dropped socket, or ambiguous HTTP 5xx response:
  1. **Read back destination state first** (query remote ref, registry version endpoint, or target file hashes) to learn whether the write committed.
  2. Retry only if the destination definitively did not receive the write and the retry is idempotent.
- **Partial multi-target failure:** Respect dependency order between destinations, continue independent destinations where safe, and if a downstream install/mirror fails after an upstream publish already succeeded, report exact per-target status — never silently unpublish or revert a succeeded independent destination without explicit authorization.

## 5. Four-Layer Receipt Readback Model

Every delivery report MUST classify each destination honestly along this four-level verification ladder — never conflate upload success with end-to-end runtime verification:

| Verification Layer | Concrete Evidence Required | Common Misclassification to Avoid |
| --- | --- | --- |
| **1. Delivered** | Read back exact remote SHA/digest, downloaded package bytes, or per-file SHA-256 on target filesystem (explicitly noting any deterministic host normalization) | Trusting HTTP 200 or `cp` exit 0 without verifying written bytes/revision |
| **2. Discoverable** | Registry index query, package resolver dry-run, or host skill/plugin listing returns the new version/path | Assuming uploaded package is immediately indexed or visible to host discovery |
| **3. Loaded** | Target host/runtime parses manifest/metadata and imports module cleanly without schema, dependency, or version errors | Assuming valid files on disk parse cleanly in the target host environment |
| **4. Exercised** | Real invocation of the delivered/installed artifact executes expected behavior and passes its acceptance oracle | Treating build-time tests inside the git checkout as proof of the installed artifact |

## 6. Per-Destination Completion Receipt Template

Record concise structured evidence for every requested destination:
- `destination`: exact path, registry URL, or remote ref
- `effect`: `edit` (local staging) or `publish` (remote/external)
- `prior_state`: previous revision/hash or `absent`
- `outcome`: `published`, `synced`, `noop-identical`, `preserved-customized`, or `blocked`
- `readback_receipt`: verified commit SHA, artifact SHA-256, or file-count + manifest digest
- `verified_layer`: highest layer proven (`delivered` / `discoverable` / `loaded` / `exercised`)
- `rollback_artifact`: exact private backup path or revert revision (when mutated)
- `not_verified`: any layer or downstream session not exercised (plus specific next action ONLY where blocked)

## Primary References

- [SLSA: Supply-Chain Levels for Software Artifacts](https://slsa.dev/spec/v1.0/)
- [PyPA: Python Packaging & Warehouse/PyPI Immutability](https://packaging.python.org/)
- [The Update Framework (TUF): Compromise-Resilient Software Updates](https://theupdateframework.io/)
