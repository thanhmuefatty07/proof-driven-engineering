# Dependency and API Grounding

Use before introducing or changing an unfamiliar or version-sensitive dependency, API call, tool option, configuration key, or protocol integration. Apply the same discipline to standard libraries; familiarity is not evidence for a newly proposed symbol. Reuse verified unchanged evidence instead of researching every line again.

## Establish Identity Before Installation

Inspect the project manifest, lockfile, configured registry/source, installed metadata, runtime, target platform, and relevant build settings. Distinguish a declared version range from the resolved and actually running version. Do not silently upgrade the project to match a newer documentation example.

Confirm the ecosystem's distribution name, import/namespace name, owner/upstream, release, and artifact source separately. Under PyPA and packaging standards (PEP 508, PEP 517, PEP 621), distribution names (what a package manager installs) often differ from import module namespaces (for example, `PyYAML` provides `yaml`, `beautifulsoup4` provides `bs4`, `scikit-learn` provides `sklearn`). Never assume an import name can be installed directly. Verify the mapping from trusted project metadata or upstream source.

Treat a missing import as a diagnostic signal. Inspect the selected environment, module shadowing, and the locked install procedure first. Restore verified declared dependencies through the project's normal workflow when authorized. Never infer a package name from an import and install it speculatively.

For a new dependency, cross-check the official upstream release against trusted registry metadata before any installation. A registered name, popularity, or successful download does not establish intended identity or safety. Challenge typosquatting, model-invented names later registered by attackers (slopsquatting), private/public dependency confusion, unexpected aliases, and transitive/lifecycle execution hooks. Do not probe an unknown package by installing or importing it on the host. Inspect metadata and source without execution first; authorized execution belongs in an isolated environment. Keep credentials and private package names out of public searches.

Use the project's approved sources, locking, artifact-integrity, and provenance controls. Review meaningful lockfile and transitive changes. Pinning or hashes retain the selected artifact; neither proves that its code is benign. Do not disable integrity checks or add an untrusted registry to satisfy a missing import.

## Prove the Surface and Its Behavior (Three Stages)

Verify each layer with the least disruptive evidence available:

1. **Stage 1 (Identity):** Confirm package identity and exact resolved version in project lockfiles or manifests (`pyproject.toml`, `requirements.txt`, `package-lock.json`, `Cargo.lock`, `go.mod`). Distinguish declared ranges from installed versions.
2. **Stage 2 (Surface Inspection):** Inspect version-matched export symbols, classes, and functions using safe runtime reflection (for example, `python -c "import mod; print(dir(mod))"`, `inspect.signature()`, or static type stubs `.pyi`). Never guess parameter names, optional flags, or return shapes. If a signature is unavailable to reflection, use official version-matched documentation and source; do not fabricate it.
3. **Stage 3 (Target Probe):** Exercise the actual consumer in the target environment when safe and authorized. If a probe would have external effects, use an approved isolated target or report the gap. Include negative and boundary cases where important assumptions can fail. A mock that accepts invented members cannot validate a third-party contract; successful import or compilation alone does not prove runtime semantics. Never patch a dependency or invent a compatibility shim merely to hide an unsupported call.

Unsupported symbol or argument errors reject the current hypothesis. Reinspect the installed version, import shadowing, documented surface, and call shape before changing code. Do not try random names or flags, broad exception catches, unsafe type escapes, fabricated responses, or skipped validation until something appears to work.

## Evidence Record and Stopping Conditions

Keep a compact record when needed:

`assumption -> identity/version -> primary source or local path/hash -> probe/check and actual result -> remaining limit`

Invalidate the record when dependency resolution, source, configuration, platform, or runtime changes. Keep project evidence in an approved local or private location.

When offline or when documentation is incomplete, use trusted installed source/types and a bounded local probe, or rely on a verified existing primitive. If the required contract remains unknown, mark that requirement `NOT VERIFIED - <reason>` and ask only for the missing access or decision that actually blocks it. Do not substitute an unrequested architecture or invent an implementation of a vendor contract.

Broaden research when primary sources disagree or leave a material assumption open. Stop when identity, version, surface, behavior, and affected acceptance are established at the required risk level. Source count is not a quality metric.

## Primary References

- [USENIX Security: Package Hallucinations (Spracklen et al., 2025)](https://www.usenix.org/conference/usenixsecurity25/presentation/spracklen)
- [PyPA Distribution Package vs Import Package](https://packaging.python.org/en/latest/discussions/distribution-package-vs-import-package/)
- [PEP 508 - Dependency Specification for Python Software](https://peps.python.org/pep-0508/)
- [PEP 517 - Build System Interface](https://peps.python.org/pep-0517/)
- [PEP 621 - Storing Project Metadata in pyproject.toml](https://peps.python.org/pep-0621/)
