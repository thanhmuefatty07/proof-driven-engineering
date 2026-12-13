# Zero-Downtime Data, Schema & Contract Migration Playbook

Use this reference alongside `pde-migrate` whenever changing persistent database schemas, storage layouts, wire protocols, or public API contracts that must survive rolling deployments, concurrent readers/writers, interruptions, and rollbacks.

## 1. Consumer, Contract & Precision Inventory

Before drafting DDL or backfill code, map every active actor and invariant:
- **Producers & consumers:** Online services (v1 and v2), mobile/offline clients, cron/batch jobs, webhook workers, analytics/ETL exports, caches, retry/dead-letter queues, read replicas, generated schemas, and restore tooling (include only those actually present).
- **Semantic invariants:** Source of truth, primary/natural keys, uniqueness constraints, units (currency minor units, bytes, milliseconds), numeric precision (`NUMERIC`/`Decimal`/64-bit integer cents — never lossy `float` for money or large IDs `> 2^53`), nullability vs. empty string vs. missing field, time zones/DST, and retention windows.
- **Data security boundary:** Never copy production customer records into an uncontrolled local workspace or commit dumps to version control. Use synthetic high-fidelity fixtures (including boundary values like `90071992547409.93`, negative adjustments, nulls, Unicode, and duplicates) for local verification.

## 2. Five-Phase Expand -> Transfer -> Switch -> Retire Protocol

| Phase | Purpose & Required Invariants | Required Verification | Stop / Recover Trigger |
| --- | --- | --- | --- |
| **1. Inspect** | Inventory schema, active v1/v2 readers & writers, table volume, lock/replication headroom, backup mechanism, and authority ceiling | Confirmed current schema, consumer list, exact invariants, and named rollback owner | Scope is ambiguous, backup path is untested, or recovery would destroy unique state |
| **2. Expand** | Add new columns/tables/endpoints compatibly (nullable or fast metadata default); install **pure-SQL** dual-write sync so v1 writes populate v2 (and vice versa if bidirectional) | Separate concurrent DB connections (`v1_writer`, `v1_reader`, `v2_reader`, `migrator`) all succeed with zero errors and exact synced values | Mixed versions misread, reject, lock-timeout, or overwrite data; or trigger depends on a connection-local app UDF |
| **3. Transfer** | Backfill historical records in bounded keyset-cursor batches with checkpoint persistence and lock/lag throttling; never overwrite newer concurrent writes | Mid-batch crash + resumed rerun produces zero duplicates, zero gaps, and bounded lock wait under live concurrent writes | Duplicate rows, skipped IDs, silent drift, or unacceptable lock/replication-lag spikes |
| **4. Switch** | Compare v1 vs. v2 read outputs (shadow read or exact reconciliation), then cut over traffic/views/default readers cleanly | Independent exact total/checksum reconciliation matches 100%; consumer error rate, latency, and invariants hold | Switch back to v1 immediately while compatible; past compatibility, run rehearsed forward repair |
| **5. Retire** | Remove deprecated columns, triggers, tables, or v1 endpoints | Zero remaining v1 traffic/jobs/replicas observed over the retention window **AND** explicit authorization to cross the last reversible point | Hold Retire indefinitely whenever old consumers remain or explicit authorization is missing |

## 3. Concurrent Mixed-Version Safety & Eliminating UDF Traps

Single-connection migration tests routinely miss catastrophic production defects:
1. **Pure DB-Native Dual-Write Sync:** Triggers, check constraints, and generated columns run inside the database engine on *every* client connection. Never rely on a connection-local Python/Node/Go user-defined function (e.g., `sqlite3.Connection.create_function`) inside a schema trigger — the moment an independent v1 process opens its own connection and executes an `INSERT` or `UPDATE`, the trigger crashes with an unknown function error. Express parsing and normalization in pure native SQL (for example, exact 64-bit integer string-to-cents conversion using `INSTR`, `SUBSTR`, `LENGTH`, and `CAST(... AS INTEGER)` with zero floating-point casts).
2. **Multi-Connection Verification Harness:** Test Expand and Transfer using **four separate connections** simultaneously (with realistic `busy_timeout` / `lock_timeout` settings):
   - `conn_migrator`: applies DDL and executes cursor-batched backfill.
   - `conn_v1_writer`: executes real v1 `INSERT`/`UPDATE` statements concurrently during backfill (including boundary amounts like `90071992547409.93`, `42`, `7.5`, `-0.01`).
   - `conn_v1_reader`: verifies v1 queries see unbroken semantics throughout.
   - `conn_v2_reader`: verifies v2 queries see exact backfilled + live-written rows without partial or drifted states.
3. **Avoid Clobbering Live Writes:** During Transfer, restrict backfill `UPDATE` predicates (e.g., `WHERE id > :cursor AND id <= :batch_end AND new_col IS NULL` or guarded by version/updated_at) so a slower backfill batch cannot overwrite a fresher value already synced by a live v1 write or trigger.

## 4. Bounded Resumable Backfill Discipline

- **Keyset pagination, never `OFFSET`:** Scan ordered primary keys (`WHERE id > :last_id ORDER BY id LIMIT :batch_size`) so performance stays $O(1)$ per batch instead of degrading to $O(N^2)$ and rows shifting mid-scan cannot be skipped or duplicated.
- **Durable cursor & idempotency:** Commit the checkpoint cursor alongside or cleanly synchronized with each batch. Running the migrator twice over an already-backfilled range must be a no-op producing identical totals and checksums.
- **Interrupt-and-resume test:** Explicitly abort a backfill after $k$ batches, allow concurrent v1 writes while paused, resume from the saved cursor, and confirm full exact reconciliation at completion.

## 5. Exact Reconciliation Beyond Row Counts

`COUNT(*) == COUNT(*)` is necessary but grossly insufficient — a migration can preserve row count while silently corrupting precision, signs, nullability, currency units, or foreign keys.
- **Derive the oracle independently:** Compute expected values directly from authoritative source columns using an independent exact implementation (e.g., Python `decimal.Decimal` with exact scale validation), never by calling the migration's own conversion helper.
- **Multi-level reconciliation checks:**
  1. Exact row count match (`v1_count == v2_count`) and zero unpopulated non-null target rows.
  2. Exact aggregate sum match using exact arbitrary-precision integers (never IEEE-754 `REAL`/`DOUBLE` sums).
  3. Order-independent or key-ordered cryptographic content checksum (e.g., SHA-256 over canonical `id|exact_v2_value` pairs) catching swapped rows or offsetting `+1 / -1` cent errors that sums alone would miss!
  4. **Negative tamper check:** Confirm the reconciliation oracle fails loudly when a single test row is perturbed by 1 unit (e.g., 1 cent).

## 6. WAL-Safe Backup, Restore Rehearsal & Last-Reversible-Point Governance

- **Online backup consistency:** Copying raw database files (`cp`/`shutil.copyfile`) while a database operates in WAL mode (`PRAGMA journal_mode=WAL`) risks capturing an inconsistent page image or omitting uncommitted `-wal`/`-shm` sidecar frames. Always capture backups via the engine's consistent online backup API (`sqlite3.Connection.backup()`, `pg_basebackup`, snapshot-consistent `pg_dump`, or quiesced LVM/ZFS snapshot).
- **Rehearse the restore:** Copy the backup to an isolated scratch location, execute the restore procedure, run engine integrity verification (`PRAGMA integrity_check` / catalog checks), and verify exact reconciliation totals/checksums against the pre-migration baseline. An untested backup file is an unverified assumption, not recoverability.
- **Last Reversible Point:** Document clearly:
  - What exact step makes rollback impossible or lossy (e.g., dropping `amount_text`, stopping dual-write sync once v2-only fields accept writes, or truncating legacy partitions).
  - Who holds authority to approve crossing that point.
  - What forward-repair playbook replaces rollback once crossed.
- **No accidental live execution:** Never execute live DDL, backfill, cleanup, or rollback merely because a design document or runbook lists those commands.

## 7. Public API & Wire Contract Evolution

When evolving HTTP, gRPC, GraphQL, queue message, or file schemas:
- Distinguish **field omitted** vs. **explicit `null`** vs. **empty string/array** across serializers and languages.
- Verify error codes, validation boundaries, pagination cursors, idempotency keys, and feature-flag transitions under mixed client/server versions.
- At strict security/authority boundaries, reject unexpected authority-bearing fields; where the wire protocol explicitly specifies forward-compatible extensibility (e.g., Protobuf unknown fields, versioned JSON envelopes), verify old clients safely ignore benign additive fields and verify downgrade behavior when rolling back a deployment.

## Primary References

- [Martin Fowler & Pramod Sadalage: Evolutionary Database Design](https://martinfowler.com/articles/evodb.html)
- [Martin Kleppmann: Designing Data-Intensive Applications — Schema Evolution & Rolling Upgrades (2017)](https://dataintensive.net/)
- [SQLite Documentation: Write-Ahead Logging (WAL) & Online Backup API](https://www.sqlite.org/backup.html)
- [PostgreSQL Documentation: Lock Monitoring & Safe DDL Patterns](https://www.postgresql.org/docs/current/explicit-locking.html)
