# Change stored data or a shared contract

Map each producer, consumer, persistent representation and supported version. Include offline
clients, scheduled jobs, caches, retries, replicas, generated schemas, exports and restore paths
only where present. Identify units, nullability, key semantics, precision, time zones, retention
and the source of truth. Never copy production records into an uncontrolled workspace.

| Phase | Required observation | Stop or recover when |
| --- | --- | --- |
| Inspect | Current schema, active readers, data volume, integrity and recovery authority | Scope is unclear or recovery would destroy unique state |
| Expand | Old readers still work with the new representation or rollout explicitly excludes them | Mixed versions misread, reject or overwrite data |
| Transfer | Bounded batches, restart cursor, idempotent replay and reconciliation under concurrent writes | Duplicates, gaps, drift or unacceptable lock/replication load |
| Switch | Compare old/new reads, errors, latency and invariants at the consumer | Switch back if still compatible, otherwise apply a rehearsed forward repair |
| Retire | No remaining old consumers and explicit authorization for irreversible removal | Keep the old path while either condition is missing |

Test an upgrade from an actual supported prior format, mixed-version reads/writes when allowed,
an interrupted batch and a rerun. Derive expected keys, values, totals or hashes independently.
Counts can agree while identities or precision are corrupted. Check restore with a safe copy
when applicable. A backup file alone does not establish recoverability.

For public APIs check field omission versus null, validation, errors, pagination, feature flags
and downgrade behavior. Reject unsafe unknown fields at strict boundaries. Preserve forward
compatibility where the protocol explicitly allows unknown fields. For a destructive or lossy
change identify the last reversible point and who can authorize crossing it. Never run live
migration, cleanup or rollback solely because the plan mentions it.
