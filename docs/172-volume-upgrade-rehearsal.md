# Checkpoint 172 - Protected connection-volume upgrade rehearsal

[MG-098](22-issue-backlog.md) · [NFR-009/011](02-requirements-and-acceptance.md) · [ADR-0046](adr/ADR-0046-approved-connection-volume.md) · [Encrypted volume restore](171-encrypted-volume-restore.md)

## Rehearsal scope

Read the shared synthetic source only, take a consistent encrypted logical backup, and restore it into a fresh UUID-owned database on the isolated PostgreSQL 18.7 test server. Upgrade schema 0030 through 0031 and 0032, preserve historical data and schema, exercise empty rollback, and refuse rollback after approved limit history. Restore a second post-approval archive into another fresh database and verify its data, recovery record, roles, indexes and retained guard. Preserve every shared database, service and volume.

The inspected surfaces were AGENTS, the implementation and database/auth/release skills, requirements, roadmap, ADR-0046, both migrations, baseline and detection contracts, application readiness, current recovery checks, test migration configuration, pinned environment and the established snapshot/DPAPI/Docker helpers. The implementation under test was 0b8f46c; the shared checkout remained clean at 73d00b4.

## Actual results

The final rehearsal passed in 22.78 seconds, including guarded cleanup. Its source snapshot contained 62 tables, 638 rows, 220 indexes and 1,137 validated constraints. All original rows and columns survived the additive upgrade. Old connection limits were null; only the nullable bounded limit, its constraint, frozen NET-004 catalog entry and six planned rule constraints changed. Indexes, sequences, extensions and unaffected constraints matched. Alembic found no new upgrade operations.

Before approval, a combined downgrade reproduced the original logical data and schema and a second upgrade repeated preservation. Readiness changed 503, 200, 503, 200 as the clone moved between schemas 0030 and 0032. The current worker refused the old schema with migration_required. Existing administrator, analyst and viewer logins/read permissions passed; non-administrators could not publish a limit.

On the clone only, an administrator approved the exact decimal limit 9007199254740993 and then explicitly disabled the current limit. The immutable approved revision remained. A combined 0032-to-0030 downgrade refused that history with the 0031 recovery-decision guard. The surrounding transaction rolled back the intermediate 0032 catalog and constraint changes exactly. Two bounded upgraded-worker smoke runs reported zero failed work. No legacy event acquired a NET-004 task, evaluation or alert, including while the new limit was configured.

The post-approval archive restored all 62 tables and 672 rows exactly, with indexes, sequences, extensions and logical schema. Direct recovery and the separately encrypted portable version 7 record agreed. The restored database retained the atomic downgrade refusal, passed pg_amcheck parent/root/heap-index checks and model-drift checks, and authenticated all three roles with the expected read restrictions. Its audit chain remained valid.

The source archive was 335,103 bytes, protected as 335,318 bytes; the post-approval archive was 341,070 bytes, protected as 341,286 bytes. Both DPAPI CurrentUser archives round-tripped exactly and rejected modified ciphertext. No plaintext archive was written. Container identities, owned database OIDs and absence of active connections were checked before dropping only the two newly created databases; their absence was confirmed.

## Comparison failures and correction

Five earlier comparison attempts failed and each removed both owned databases. Exact row/index/sequence/extension comparisons passed. PostgreSQL's deparsed CHECK text changed parentheses or array casts after dump/restore or constraint recreation. PostgreSQL documents pg_get_constraintdef as a reconstructed definition. [Official function documentation](https://www.postgresql.org/docs/18/functions-info.html)

The one-off comparison now reparses both differing CHECK definitions on matching temporary tables in the owned clone and requires PostgreSQL's resulting definitions to be equal. Table, constraint name, type, validation status, column and constraint membership checks remain exact. Six checks required this comparison during initial restoration, six during empty rollback and six during the second restore. No constraint is omitted, no data check is relaxed, and no production code or migration correction was necessary.

The local driver is artifacts/checkpoint172-volume-upgrade.py; ignored artifacts/checkpoint172-upgrade-report.json records the implementation, driver/helper hashes, aggregate outcomes and encrypted artifact references. Earlier failure reports remain separate. The run uses read-only repeatable-read source transactions, pg_export_snapshot, binary pg_dump -Fc, bounded private files, DPAPI, single-transaction pg_restore, current migrations, authenticated APIs, worker smoke checks, direct/portable recovery and pg_amcheck. Ruff format and lint passed for the driver.

The complete-path staged scan found zero secrets across eight documentation paths and verified seventeen added local Markdown links. The additional ignored driver/report scan flagged five high-entropy values; each was verified against the actual Git commit, driver/helper file hash or decrypted archive hash. They are digests, with zero credential findings and no scanner-filter changes. Whitespace checks passed.

## Limits and next checkpoint

This qualifies a local logical upgrade and restore. It does not promote the shared developer app, establish managed/off-host recovery, PITR, production secret custody or agreed RPO/RTO. The shared schema remains 0030, investigation retirement remains disabled there and external AI stays disabled. Broad browser/backend suites, builds, native Zeek, capacity and dependency/image audits were not repeated for this operational rehearsal; their earlier evidence and release gates remain.

Prepare the concrete protected developer promotion with a fresh quiesced backup, exact restore, schema 0032 migration, disabled initial limits, API/dashboard/worker restart and live role review. Preserve MG-075 provider enablement, passive identity approval, later MG-066 lifecycles, MG-067/103 managed recovery and all retained release gates.
