# Checkpoint 135 - Recovery of revoked sensor proof erasure

[MG-066](22-issue-backlog.md), MG-067, MG-103, [NFR-009 and NFR-011](02-requirements-and-acceptance.md). This checkpoint extends the offline checker for the [schema0024 credential cleanup](134-revoked-sensor-proof-retention.md). The shared developer demo stays on schema0023.

## Proof coverage

The checker verifies the complete audit chain and candidate lineage before comparing retention authority. For each tenant it joins a credential erasure receipt to its exact policy revision and verifies one matching approval audit event. It reads a bounded stream of matching credential rows. Each marker must point to a recorded receipt, fit the approved revocation cutoff, and have both stored proof fields absent. The number of markers assigned to each receipt must match its count.

The direct comparison checks exact receipt identity and a digest of the approval, policy details and every retained credential binding. The canonical version 3 record preserves existing source and browser-session evidence and adds a count of credential receipts, a count of erased proofs, and the credential binding digest. Credential identifiers and revocation rationale contribute to the digest. The query checks proof absence without reading the proof values. Successful CLI output includes `credential_receipt_count` and `credential_erasure_count`.

On schema0024 the checker accepts a version 1 or 2 record for credential coverage only with the exact captured audit and zero credential receipts. This prevents an older format from approving an unseen audit suffix. Version 3 can accept a matching older audit prefix when all captured retention bindings are present. Restore operators still need a separately trusted current fingerprint and evidence for later approvals. [Operator guide](63-local-backup-and-restore.md)

## Verification

- The initial integration test reproduced the checkpoint134 restore block after a real approved cleanup. The final native suite passed 63 tests in 103.26 seconds with PostgreSQL required. It covered credential cleanup and recovery, source and browser-session retention recovery, the CLI and the record parser. Changed or missing receipt membership, including substitution at the same count, failed verification.
- The isolated PostgreSQL 18.7 WAL rehearsal passed in 47.71 seconds. The verified base backup lacked the erasure receipt and was blocked. Recovery to the named point while the reference was offline preserved all 56 checked tables and 53 rows, including the exact marker and audit. A later policy change was excluded. The revoked credential returned 401, its replacement could replay the same original records, and changing the marker blocked verification.
- Ruff and mypy passed. Mypy checked 170 files. The 82-operation OpenAPI and browser contract checks passed. The API wheel and source distribution built. The offline verifier has no browser changes.
- The shared developer API readiness and web routes returned HTTP 200. The recovery lab left no labelled Docker containers or volumes.

## Next

[Checkpoint136](136-revoked-sensor-proof-settings.md) adds the Settings policy, explicit approval and receipt reconciliation. Rehearse coordinated promotion next. MG-066 heartbeat and rate-bucket retention, other lifecycle classes, MG-067/103 managed recovery, and broader integration and release gates remain open.
