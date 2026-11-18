# Checkpoint 131 - Browser-session receipt recovery

[MG-066](22-issue-backlog.md), MG-067, MG-103, [NFR-009 and NFR-011](02-requirements-and-acceptance.md). This checkpoint extends the existing offline recovery checker and [ADR-0045](adr/ADR-0045-source-retention-state.md) to the browser-session cleanup introduced in [checkpoint129](129-browser-session-retention.md).

## Recovery proof

A successful receipt comparison requires the same operation, cleanup actor, policy version and duration, execution time, cutoff and removed count. It also compares the bound policy revision, including its approval provenance and rationale. The checker requires each receipt to have one matching tenant-scoped audit event. It verifies the bounded hash chain and checks lineage before comparing approvals.

The two-database check compares complete receipt bindings in separate read-only, repeatable-read snapshots. The portable version 2 record adds a bounded receipt count and binding digest per tenant. It retains the existing source fence digests and audit prefix hashes. It contains the digest of receipt and policy facts, rather than their contents. The independent fingerprint still authenticates the whole file. Successful CLI output includes `session_receipt_count` alongside the existing counts and status.

The checker reads canonical version 1 files. On the current schema, a version 1 file qualifies only with the exact captured audit head in each tenant and zero session receipts. A shorter prefix or any session receipt requires version 2 evidence or a trusted current database comparison. A version 2 record can accept an older point only if the verified audit is a prefix and every captured source fence and session receipt is present and matches.

See the [operator restore procedure](63-local-backup-and-restore.md) and the [named-target WAL procedure](128-retention-wal-recovery.md). The independent handoff identifies the accepted capture. It must account for any later policy or cleanup approvals before service cutover.

## Verification

The initial red run reproduced both failures of the prior verifier. It accepted a snapshot from before a committed cleanup and a snapshot with a schema-valid altered removal count.

The final 44 native tests passed in 93.75 seconds. Cases covered both comparison modes, altered count and timestamps, altered policy rationale, missing and orphan receipts, same operation UUID in two tenants, the version 1 boundary, canonical version 2 parsing and existing source-retention and CLI cases. Ruff, strict mypy across 169 source files, OpenAPI and the 79-operation browser contract check, and offline API wheel and source distribution completed.

## Physical recovery rehearsal

Two physical PostgreSQL 18.7 rehearsals passed in 40.93 and 45.64
seconds. Each used a uniquely labeled disposable cluster, a separate WAL
archive, a streamed base backup with a SHA-256 manifest, and
`pg_verifybackup`. The base backup contained the expired browser session
before its cleanup was approved through the API.

The recovery CLI captured a private version 2 record. With the reference
stopped, the base-only candidate returned
`missing_session_retention_receipt`. The WAL-recovered candidate reached
the named target, matched all 55 tables and 28 rows before application
startup, and passed the CLI with one session receipt. The later policy
revision was outside the selected target.

The restored API accepted the existing active administrator session,
and replay of the original approval returned the same receipt. The
expired session stayed absent, the protected session remained, and
the audit chain verified. The normal authentication rate budget was
the only table permitted to differ after the API replay. Changing the
count in the isolated candidate returned
`session_retention_receipt_mismatch`.

The first two rehearsal attempts stopped at pytest fixture discovery.
Explicitly loading the repository plugin and authentication fixtures
resolved both. The completed rehearsals removed their owned containers
and volumes. Evidence is under `artifacts/checkpoint131-*` and
`artifacts/test_checkpoint131_session_wal.py` in the retention worktree.
The shared API and dashboard each returned HTTP 200.

## Next

[Checkpoint132](132-schema0023-cutover-rehearsal.md) rehearsed the schema0023 cutover in an exact developer clone. Coordinated promotion to the shared demo is next. MG-066's other entity classes, managed archive custody under MG-067/103, and broader integration and release gates remain open.
