# Dependency and API Grounding

## Establish Identity Before Installation
Signals: package identity, distribution name, import name, PEP 508, slopsquatting, typosquatting, lockfile
Path signals: pyproject.toml, requirements*.txt, package.json, Cargo.toml, go.mod

Check manifests, lockfiles, registries, installed metadata, runtime, and platform; distinguish declared ranges from resolved versions. Verify distribution name vs import namespace (PEP 508/517/621: `PyYAML` -> `yaml`, `beautifulsoup4` -> `bs4`, `scikit-learn` -> `sklearn`). Treat missing imports as a diagnostic signal (venv/shadowing/lockfile)—**never** install a guessed package (slopsquatting ban). Cross-check new deps against upstream releases and review unknown packages statically without running install hooks. Keep secrets/private names out of web queries.

## Prove the Surface and Its Behavior (Three Stages)
Signals: three-stage grounding, inspect.signature, type stubs, pyi, local probe, reflection
Path signals: *.py, *.pyi, *.d.ts, Cargo.lock, package-lock.json

1. **Stage 1 (Identity):** Confirm package identity and locked version in manifests/lockfiles.
2. **Stage 2 (Surface):** Verify exports, signatures, and flags via safe reflection (`dir()`, `inspect.signature()`), `.pyi`/header stubs, or version-matched official source—never memory.
3. **Stage 3 (Probe):** Exercise the real local consumer (with negative/edge cases) when authorized. Mocks accepting invented members prove nothing; never shim unsupported calls.

Unsupported symbol/arg errors refute the hypothesis; reinspect installed version and shadowing before editing.

## Evidence Record and Stopping Conditions
Signals: evidence record, stopping condition, offline research, NOT VERIFIED
Path signals: docs/*, REPORT.md

Record: `assumption -> identity/version -> primary source or local path/hash -> probe result -> limit`. Invalidate on lockfile/runtime/platform changes. Offline, use installed source/stubs or verified primitives and mark gaps `NOT VERIFIED - <reason>`. Stop once identity, version, surface, and behavior are proven.

## Primary References
Signals: references, USENIX slopsquatting, PyPA, PEP 508, PEP 517, PEP 621

- [Spracklen et al.: Package Hallucinations (USENIX Security 2025)](https://www.usenix.org/conference/usenixsecurity25/presentation/spracklen)
- [PyPA: Distribution vs Import Package](https://packaging.python.org/en/latest/discussions/distribution-package-vs-import-package/)
- [PEP 508](https://peps.python.org/pep-0508/) / [PEP 517](https://peps.python.org/pep-0517/) / [PEP 621](https://peps.python.org/pep-0621/)
