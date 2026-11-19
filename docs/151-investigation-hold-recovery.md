# Checkpoint 151 - Exact investigation hold recovery

[MG-066, MG-067 and MG-103](22-issue-backlog.md) · [NFR-009 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

Direct comparison and portable version 6 verify each hold and release on isolated schema0027. The verifier binds the tenant, typed case, hold revision, reviewed case version, successful audit actor and operation reference to the recorded server time. The sequence starts with placing a hold and alternates with release. Audit order advances while reviewed case versions and server times are nondecreasing. The reviewed version must have human history for a manual case. An automatic case may use its registered starting version before it has human history.

The portable record adds a per-tenant revision count and digest and keeps case, actor and operation identifiers inside the digest. The CLI reports `investigation_hold_count` and `active_investigation_hold_count`. Versions 1 through 5 require the complete captured audit and zero hold history. Keep each target's record and trusted fingerprint in separate custody and verify the restore with application writers offline. Schema downgrade still refuses recorded hold history or its audit. [Backup and restore runbook](63-local-backup-and-restore.md)

## Verification

- All 50 focused PostgreSQL and portable-record cases passed in 79.36 seconds. They cover the three case kinds, exact hold and release counts, wrong actors or reviewed versions, early timestamps, missing or duplicated history, and a changed timestamp with the original counts. The initial runs exposed the missing version 6 support, the stored audit outcome and a test fixture that omitted the existing fence from its audit count. The final run passed with all three corrected.
- PostgreSQL 18.7 verified the base backup and restored both named WAL points with the reference stopped. The physical rehearsal passed in 97.81 seconds. The base was refused for the missing hold, and the active target was refused for the missing release. The active target matched 61 tables and 34 rows and reported one revision and one active hold. The release target matched 61 tables and 39 rows and reported two revisions and zero active holds. Both restored APIs returned the exact receipt on lookup and replay. The release restore excluded a later reopen. A one-microsecond change to either restored revision was refused.
- A PostgreSQL snapshot in America/New_York initially missed a one-hour shift during daylight saving fallback in the direct comparison. The verifier now compares UTC instants. All 51 focused cases passed in 56.94 seconds, including refusal of the altered timestamp and verification of a real hold and release spanning the repeated hour. The physical rehearsal passed again in 79.03 seconds, and the updated API built offline.
- The previous committed checker produced canonical version 5 bytes for an actual saved-filter expiry on PostgreSQL. The current checker preserved the erasure digest, verified the full record, and refused an audit prefix with an unverified suffix. That compatibility case passed in 15.97 seconds.
- All 92 broader PostgreSQL retention and recovery CLI regressions passed in 441.29 seconds. They cover source fences, browser-session receipts, revoked sensor proofs, heartbeat diagnostics and saved-filter expiry.
- Ruff lint and format and strict mypy across 173 sources passed. The generated OpenAPI and browser contracts matched all 93 operations. The offline API wheel and source distribution built, and the wheel contents matched both changed recovery modules.
- The checkpoint secret scan found zero findings in 18 paths. The developer API readiness endpoint and dashboard returned HTTP 200 on schema0026.

## Windows secret scan

The standard scan exceeded the Windows process argument limit at 35,308 UTF-16 units. It now submits the same files and filters in bounded batches. All seven scanner and filter tests passed. The full `python -m scripts.check_secrets` run scanned 831 files and reported zero findings.

## Next

MG-066 continues with administrator review in the browser and a protected schema0027 cutover rehearsal. The developer app remains on schema0026. The separate investigation expiry policy and evidence graph, managed off-host storage and scheduling under MG-067/103 and broader release gates remain open.
