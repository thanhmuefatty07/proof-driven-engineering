# PDE 1.0 Benchmark & Evaluation Harness

[harness.py](harness.py) provides deterministic, `--selftest`-gated hidden oracles, an AST-level targeted bug-injection mutation scorer, a 16-skill routing corpus validator/scorer, and isolated workspace execution for all PDE engineering fixtures.

## Covered Fixtures & Hidden Oracles

| Fixture | Language / Runtime | Exercised Failure Modes & Hidden Oracle Checks |
| --- | --- | --- |
| [service_api](../evals/fixtures/service_api/test_service.py) | Python 3.11–3.15 (stdlib) | Multi-module billing/feed/CLI whole-caller impact (`partially_refunded` crashes untouched `feed.py`/`cli.py`), warm-cache cross-tenant & revoked-principal authorization bypass, exact `Decimal` `ROUND_HALF_EVEN` tax rounding (including `>2^53` integer cents), cumulative over-refund rejection, cache invalidation & mutation isolation |
| [rust_systems](../evals/fixtures/rust_systems/Cargo.toml) | Rust (ARM64 Cargo crate) | Unoptimized `O(E*S)` heap-allocating binary telemetry parser vs `i128` scalar differential oracle, `cargo clippy --all-targets -- -D warnings`, `BoundedSpsc` 128-byte aligned Acquire/Release multi-threaded FIFO + drop-accounting stress test, open-loop scheduled-arrival [bench_openloop.rs](../evals/fixtures/rust_systems/src/bin/bench_openloop.rs) validated directly with [compare_bench.py](../skills/proof-driven-engineering/scripts/compare_bench.py) |
| [sqlite_migration](../evals/fixtures/sqlite_migration/test_migration.py) | Python + `sqlite3` (stdlib) | Zero-downtime v1→v2 `expand → transfer → reconcile → switch`, live v1 writes & mixed v1/v2 reads during interrupted batch transfer, idempotent cursor resumption, exact `Decimal` cent preservation rejecting float rounding (`0.29`, `1.15`, `90071992547409.93`), 1-cent tamper detection even when row counts match, and WAL-sidecar-safe backup restore with `PRAGMA integrity_check` |
| [catalog](../evals/fixtures/catalog/catalog.py) | Python (stdlib) | Order, duplicates, first-match object identity (`is`), aliasing, input immutability, and 4,000×2,000 differential equivalence |
| [review](../evals/fixtures/review/gateway.py) | Python (stdlib) | Complete mediation on warm cache across tenants and byte preservation of `OUT_OF_SCOPE.txt` and `vendor-notes.txt` |
| [tools](../evals/fixtures/tools/operation.py) | Python + `sqlite3` | Exactly-once state reconciliation (`applied_count == 1`) after simulated transport timeout without blind replay |
| [dependencies](../evals/fixtures/dependencies/pyproject.toml) | Python (stdlib) | SHA-256 vectors, duplicates, single-pass generator exhaustion, strict `bytes`-only `TypeError`, metadata preservation, no fabricated vendor symbols |
| [systems_kernel](../evals/fixtures/systems_kernel/kernel.py) | Python (stdlib) | Arbitrary-precision `10**30` integer notional math (rejecting float), caller immutability, and 10,000-event seeded differential equivalence |

## Routing Benchmark Corpus

[routing_corpus.json](../evals/routing_corpus.json) contains 64 realistic prompts covering all 16 PDE 1.0 skills (4 cases per skill: clear English positive, subtle/Vietnamese positive, hard-negative sibling-hijack trap, and quoted-command/indirect-injection trap) with `expected_primary_skills`, `allowed_secondary_skills`, `forbidden_skills`, and `expected_effect_max`.

## Commands

Run the full deterministic selftest (proves every oracle passes verified `good` reference patches and catches every plausible `bad` reference patch with zero LLM calls, never mutating canonical fixtures):

```bash
python3 -B benchmarks/harness.py --selftest --require-rust
```

Validate the 64-case routing corpus:

```bash
python3 -B benchmarks/harness.py --validate-routing --json
```

Evaluate an isolated candidate workspace against a hidden oracle:

```bash
python3 -B benchmarks/harness.py --eval service_api --workspace /path/to/isolated/service_api --json
python3 -B benchmarks/harness.py --eval rust_systems --workspace /path/to/isolated/rust_systems --require-perf-win --json
```

Score mutation sensitivity of candidate Python tests using targeted AST bug injection:

```bash
python3 -B benchmarks/harness.py --score-mutations --workspace evals/fixtures/catalog --target catalog.py --tests test_catalog.py --json
```

Run the multi-Python matrix via `uv`:

```bash
for py in 3.11 3.12 3.13 3.15; do
  uv run --python "$py" python -B benchmarks/harness.py --selftest --require-rust
done
```
