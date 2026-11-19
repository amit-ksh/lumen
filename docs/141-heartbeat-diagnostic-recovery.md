# Checkpoint 141 - Heartbeat diagnostic erasure recovery

[MG-066](22-issue-backlog.md), MG-067, MG-103 and [NFR-009/NFR-011](02-requirements-and-acceptance.md). The isolated schema0025 candidate verifies [heartbeat diagnostic erasure](140-heartbeat-diagnostic-retention.md). The shared developer app remains on schema0024.

## Recovery coverage

The direct comparison and version 4 portable record bind each tenant's erasure receipts to the exact approved policy and audit entry. Each retained heartbeat marker must belong to one approved receipt, meet its cutoff, have all five diagnostic fields absent and still qualify as finalized, unpinned history. The verifier uses the same eligibility predicate as approval for the latest heartbeat, successful jobs, terminal timer and SYS-001 episode protections.

The digest binds marker membership, original heartbeat row and key, sensor and credential, sequence, canonical request digest, receipt time and predecessor time. The record contains per-tenant counts and digests. It reads absence checks without selecting diagnostic field values. Credential verification keeps its prior canonical order and fields. The CLI includes `heartbeat_receipt_count` and `heartbeat_erasure_count` in successful coverage.

Version 4 carries source fences, browser-session receipts, credential proof erasures and heartbeat diagnostic erasures. On schema0025, versions 1 through 3 can only establish heartbeat coverage when there are zero heartbeat erasure receipts and the whole captured audit matches. Existing older class checks still apply. Operators need a separately trusted fingerprint that reflects the accepted point, including any approvals since capture. [Backup and restore runbook](63-local-backup-and-restore.md)

## Verification

- The first test reproduced the guarded recovery block after an actual heartbeat cleanup. The same case passed after adding exact coverage. The negative cases include changed replay facts, a deleted marker, latest-marker substitution, unchanged totals with changed receipt assignment, altered policy and duplicate audit.
- PostgreSQL 18.7 verified the base backup and restored archived WAL to a named approval point with the reference offline. That rehearsal passed in 42.52 seconds. The base backup was blocked for the missing approval. The named point restored all 57 compared tables and 59 rows, one approval and two erased markers. A later policy revision was excluded. The restored API preserved its latest diagnostics, returned the original replay timestamp, rejected conflicting replay and returned the original approval receipt. Altering a retained request digest blocked the restored copy. The Docker lab removed its labeled resources.
- Strict mypy passed across 171 source files. Ruff and the 85-operation OpenAPI and browser contract checks passed. The offline API wheel and source distribution built. The change does not alter browser behavior.
- The developer API readiness and dashboard returned HTTP 200 on schema0024.
- The affected PostgreSQL, record and CLI selection passed all 84 cases in 156.77 seconds. An additional test used the prior committed verifier to capture version 3 with a real credential erasure receipt. The current verifier accepted those bytes and produced the same credential digest. That test passed in 5.51 seconds.

## Next

[Checkpoint142](142-heartbeat-diagnostic-settings.md) adds administrator Settings. MG-066 continues with the schema0025 restore and migration rehearsal and coordinated promotion with the policy disabled. Other entity lifecycles, managed off-host recovery under MG-067/103 and broader release gates remain open.
