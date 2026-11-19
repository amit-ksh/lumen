# Checkpoint 153 - Protected schema0027 cutover rehearsal

[MG-066 and MG-067](22-issue-backlog.md) · [NFR-009 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

A read-only repeatable-read snapshot of the local synthetic schema0026 database verified its seed identity and audit chain. PostgreSQL 18.7 produced a 320,615-byte logical archive. Windows DPAPI CurrentUser protection passed an exact round trip and rejected modified ciphertext. Restoring the archive in a single transaction to an owned disposable database reproduced all 60 tables, 584 rows and 213 indexes.

Schema0027 added the empty investigation hold table and preserved historical rows, indexes, sequences and extensions. Alembic reported no drift after both upgrades. The empty downgrade reproduced the original snapshot. Candidate API readiness returned HTTP 503, 200, 503 and 200 across the round trip. The worker refused the old schema and ran without failures on schema0027.

On the restored database, the administrator reviewed all three typed case kinds at hold revision zero. Analyst and viewer case reads succeeded, while hold reads, receipt lookup and mutations returned HTTP 403. A wrong case kind returned HTTP 404. A request without CSRF returned HTTP 403. Once held, the fictional manual case could be resolved while its retention age basis stayed absent. Explicit release established the age basis. Lookup and exact retry returned both original receipts, and a conflicting approval returned HTTP 409.

Portable version 6 and direct comparison verified two revisions and zero active holds after release. Both verifiers rejected a snapshot missing the initial hold and a later snapshot missing the release. The audit chain verified and the earlier retention receipt counts were preserved. Alembic refused downgrade after hold history and preserved both revisions on schema0027. [Physical restore evidence](151-investigation-hold-recovery.md)

The rehearsal command completed in 17.19 seconds and removed its disposable database by verified identity. The encrypted archive and aggregate report stay in ignored artifacts. The developer API and dashboard returned HTTP 200 on schema0026.

## Next

Capture and test a fresh quiesced backup before coordinated developer promotion. Verify all six role and viewport sessions, audit continuity, zero hold changes during live inspection and worker readiness. Investigation expiry, its evidence graph, managed off-host recovery under MG-067/103 and broader release acceptance remain open.
