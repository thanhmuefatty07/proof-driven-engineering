# Zero-Downtime Data, Schema & Contract Migration Playbook

## 1. Consumer, Contract & Precision Inventory
Signals: consumer map, schema inventory, precision, cents, timezone, nullability
Path signals: migrations/*, schema*.sql, models/*, *.sql

Map all v1/v2 services, mobile/offline clients, cron/ETL, caches, queues, replicas, exports, and restore tools. Lock source of truth, keys, uniqueness, minor currency units, exact `NUMERIC`/`Decimal`/64-bit integer math (never `float` for money or IDs `> 2^53`), null vs empty vs omitted fields, timezones/DST, and retention. Never copy prod user data locally; use synthetic boundary fixtures (`> 2^53`, negatives, nulls, Unicode, duplicates).

## 2. Five-Phase Expand -> Transfer -> Switch -> Retire Protocol
Signals: expand, transfer, switch, retire, zero-downtime, dual-write, DDL
Path signals: migrations/*, alembic/*, *.sql

| Phase | Invariants | Verification | Stop / Recover |
| --- | --- | --- | --- |
| **1. Inspect** | Schema, v1/v2 actors, lock headroom, backups, ceiling | Confirmed consumers, invariants, rollback owner | Ambiguous scope or untested backup |
| **2. Expand** | Additive DDL + pure-SQL dual-write sync | Separate concurrent connections pass with exact sync | Mismatch, lock timeout, or app-UDF crash |
| **3. Transfer** | Keyset-cursor backfill + durable cursor; guard live writes | Abort + resume gives 0 duplicates, 0 gaps | Duplicates, gaps, drift, or lag spikes |
| **4. Switch** | Shadow compare v1 vs v2 reads, then cut over | Exact sum + checksum 100% match; SLAs hold | Revert to v1 if compatible; else forward repair |
| **5. Retire** | Drop deprecated columns/triggers/tables/endpoints | Zero v1 consumers over retention AND approval | Hold Retire while v1 consumers or approval lack |

## 3. Concurrent Mixed-Version Safety & Eliminating UDF Traps
Signals: concurrent connections, UDF, create_function, trigger, pure SQL, busy_timeout
Path signals: *migrat*, *.sql, db/*

1. **Pure DB-native dual-write:** Express triggers/generated columns strictly in native SQL (`INSTR`, `SUBSTR`, `LENGTH`, `CAST(... AS INTEGER)`—zero floats). Never reference connection-local app UDFs (`create_function`) in triggers; separate v1 connections crash.
2. **Four-connection harness:** Run `conn_migrator`, `conn_v1_writer`, `conn_v1_reader`, and `conn_v2_reader` concurrently with realistic `busy_timeout`/`lock_timeout` and boundary inputs.
3. **Never clobber live writes:** Guard backfill updates (`WHERE id > :cursor AND id <= :batch_end AND new_col IS NULL` or version check).

## 4. Bounded Resumable Backfill Discipline
Signals: keyset pagination, cursor, backfill, resumable, idempotent, interrupt
Path signals: *backfill*, *migrat*, jobs/*

Scan ordered keys (`WHERE id > :last_id ORDER BY id LIMIT :batch_size`) for `O(1)` batches—never `OFFSET`. Persist cursors durably per batch so reruns are idempotent. Test aborting after `k` batches, live v1 writes while paused, resume from cursor, and exact reconciliation.

## 5. Exact Reconciliation Beyond Row Counts
Signals: reconciliation, checksum, sha256, tamper check, exact sum, Decimal
Path signals: *reconcil*, *verify*, *migrat*

Never trust `COUNT(*)` alone. Use an independent exact oracle (`Decimal` with scale checks, never the migrator helper): (1) exact row count + zero unexpected nulls, (2) exact integer aggregate sum (never float), (3) key-ordered SHA-256 over canonical `id|exact_v2_value`, (4) **negative tamper check** proving a 1-unit change fails loudly.

## 6. WAL-Safe Backup, Restore Rehearsal & Last-Reversible-Point Governance
Signals: WAL, backup, restore, sqlite3.backup, pg_basebackup, integrity_check, last reversible point
Path signals: *backup*, *restore*, *migrat*, ops/*

Never raw-copy active WAL files (`cp` misses `-wal`/`-shm` frames). Use online engine APIs (`sqlite3.Connection.backup()`, `pg_basebackup`, consistent dump). Restore into an isolated scratch copy and verify `PRAGMA integrity_check` + exact checksums. Document **Last Reversible Point**, approver, and forward-repair plan. Never run live DDL from design docs.

## 7. Public API & Wire Contract Evolution
Signals: wire protocol, API evolution, null vs omitted, protobuf, pagination, downgrade
Path signals: api/*, proto/*, schema/*, serializers/*

Distinguish omitted vs `null` vs empty across serializers. Verify errors, cursors, idempotency, and flags under mixed versions. Reject unexpected authority-bearing fields; verify old clients ignore benign additive fields and downgrade cleanly.

## Primary References
Signals: references, Fowler, Kleppmann, SQLite WAL, PostgreSQL locking

- [Fowler & Sadalage: Evolutionary Database Design](https://martinfowler.com/articles/evodb.html)
- [Kleppmann: Designing Data-Intensive Applications](https://dataintensive.net/)
- [SQLite: Online Backup API & WAL](https://www.sqlite.org/backup.html)
- [PostgreSQL: Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html)
