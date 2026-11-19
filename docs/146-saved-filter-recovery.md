# Checkpoint 146 - Exact saved-filter erasure recovery

[MG-066, MG-067 and MG-103](22-issue-backlog.md) · [NFR-009 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

Direct comparison and portable version 5 verify each saved-filter expiry approval by tenant, owner and operation reference against the original audit and policy. The verifier checks the execution time and cutoff as absolute times. It verifies the exact marker membership, approval-time network event allowance and the continued absence of marked filters. A marker binds its filter identifier, owner, operation, resource, deleted version and last-saved time. The verifier reads no filter name or predicate.

Version 5 adds per-tenant counts and a digest. The recovery CLI reports `saved_filter_receipt_count` and `saved_filter_erasure_count`. Versions 1 through 4 can establish saved-filter coverage only when they match the entire audit and there are zero saved-filter approvals. Credential and heartbeat digest formats are preserved. Keep the reference or trusted fingerprint in separate custody and verify the restored database before starting writers. [Backup and restore runbook](63-local-backup-and-restore.md)

## Verification

- The final 100 PostgreSQL, portable-record and CLI cases passed in 213.48 seconds. They include two owners reusing an operation reference, a pre-approval snapshot, changed membership with the same totals, modified policy time, duplicate audit, a resurrected filter, and role and cutoff violations.
- The daylight-saving case first exposed a valid cutoff rejected during the repeated local hour. Both sides now compare UTC instants. The final test confirms the same portable bytes and coverage in UTC and America/New_York.
- Both the physical recovery and committed version 4 compatibility cases passed in 52.38 seconds. PostgreSQL 18.7 verified the base backup and recovered archived WAL to a named point with the reference offline. The earlier restore was blocked for the missing approval. The accepted point matched all 60 compared tables and 36 rows. It preserved one receipt and two exact markers while excluding the later policy, preserving the recent filter and leaving the erased filters absent. The restored API replayed the original receipt. Changing a marker blocked verification.
- Version 4 evidence captured by the prior committed verifier remained readable and preserved the heartbeat digest for a real erasure. Strict mypy passed across 172 source files. Ruff passed, and the generated browser contract matched all 90 API operations. The API wheel and source distribution built offline. The local secret scan reported zero findings across 19 files.
- The shared developer API and dashboard returned HTTP 200 on their existing schema0025 deployment.

## Next

MG-066 continues with the private owner UI, schema0026 cutover rehearsal and local promotion. The live developer environment uses schema0025. Managed off-host storage and scheduling under MG-067/103, the remaining entity lifecycles and broader release gates stay open.
