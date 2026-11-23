# Checkpoint 203 - Rehearse the protected schema 0040 upgrade

[MG-066/067/098](22-issue-backlog.md) | [NFR-009/011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Configuration dashboard](202-configuration-erasure-dashboard.md)

The rehearsal used candidate `7525f9b` and pinned PostgreSQL 18.7. It read the approved shared synthetic database through a repeatable-read, read-only snapshot and encrypted the archive with Windows DPAPI before writing it. Migration, rollback, test mutations and cleanup ran only against owned disposable databases on the separate test server.

## Observed verification

- All 707 original rows across 62 tables matched the reviewed projections. The upgrade reached 69 tables and 244 indexes, up from 220. The 1,137 original constraints matched the reviewed changes. The new configuration periods and erased revision references started null and both new configuration tables started empty. Alembic reported no drift at four checks. The successful rehearsal took 84.34 seconds.

- Readiness returned 503, 200, 503 and 200 through original schema, upgrade, empty rollback and re-upgrade. The current worker refused schema 0030. A held reader blocked rollback. Empty rollback reproduced the original snapshot and catalogue, and re-upgrade repeated the preservation checks.
- Each of the three roles passed its scoped checks. The original manual investigation retained its event, batch and receipt pins. Original events acquired zero NET-004 tasks, evaluations or alerts.
- Eight protected histories refused rollback with an exact unchanged snapshot. The checks covered a volume approval, positive-evidence policy, expiry approval, erasure authorization, committed removal progress, configuration period, exact configuration approval and erased configuration. The corresponding restore guards were repeated against two restored histories.
- The six-record fixture replayed with the same acknowledgement before expiry. After approval, source receipt and replay returned HTTP 410. A second encrypted archive restored the committed first removal chunk. The worker resumed the same operation and completed all 12 phases. Direct comparison and the independently encrypted format 11 record agreed.
- The clone verified that configuration removal stays unavailable in the developer profile. In the test profile the administrator approved and removed one synthetic baseline and one synthetic mapping. Each removal preserved its exact operation and approval receipts. A third encrypted archive recovered both erased headers in their original publication order and both intact successors. It also recovered the completed positive-evidence operation, the original manual pins and the expired receipt boundary. Direct verification and the independently encrypted format 13 record agreed. Modified ciphertext was rejected. PostgreSQL `pg_amcheck` passed on the combined restore.
- The first attempt omitted the four `NOT NULL` catalogue entries that the migration deliberately replaces with erased-state checks. The next attempt expected newest-first history. The final comparison requires exactly the reviewed catalogue changes and actual oldest-first API ordering. A third attempt stopped at the cleanup connection guard. The remaining clone was verified idle and removed by exact owner, OID and rehearsal state. The final driver waits briefly for owned connections to close and still refuses to remove a busy database.
- The one-off driver passed Ruff lint and formatting. The final run removed all three owned databases after identity verification. Shared main remains `73d00b4`, schema `0030`.

## Next work

Shared promotion requires authorization for the exact candidate and a fresh pre-cutover backup with verified restoration. Keep optional retention policies, volume limits and external AI disabled unless separately authorized. Use the empty rollback only while every protected history guard permits it.

Continue MG-066 with a bounded dependency review of inventory identity and retained source identity. Audit lifecycle and managed recovery under MG-067/103 remain open. The rehearsal covers the synthetic developer cutover and its recovery.
