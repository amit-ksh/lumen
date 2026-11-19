# Checkpoint 148 - Schema0026 cutover rehearsal

[MG-066 and MG-067](22-issue-backlog.md) · [NFR-009 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

A read-only repeatable-read snapshot verified the shared developer database's synthetic seed identity and audit chain. PostgreSQL produced a 311,009-byte logical archive. Same-user DPAPI protection passed an exact round trip and rejected altered ciphertext. The owned disposable database restored the archive in a single transaction and matched all 57 historical tables, 566 rows and 207 indexes.

Schema0026 added the three empty owner retention tables and preserved the historical rows, indexes, sequences and extensions. Alembic found no model drift. A downgrade before policy history reproduced the original snapshot. The next upgrade repeated the preservation checks. The API returned readiness states 503, 200, 503 and 200 during the round trip. The worker refused the old schema and ran successfully on schema0026.

The viewer, analyst and administrator each saw their own disabled default. A new synthetic viewer then configured a private period and approved removal of two old filters. The recent filter survived. Viewer access to event filters returned HTTP 403. The same approval reference returned the original receipt, and a conflicting revision returned HTTP 409. A different account received HTTP 404 for the receipt. The tenant retention policy stayed intact. Portable version 5 verified the audit, the receipt and both erasure markers. Downgrade refused to discard the recorded policy and approval.

The rehearsal took 23.14 seconds and removed its temporary database by verified identity. The encrypted archive and measured evidence stay in the worktree's ignored artifacts. The shared developer API and dashboard returned HTTP 200 on schema0025. [Personal retention browser verification](147-saved-filter-retention-ui.md) · [Physical WAL recovery](146-saved-filter-recovery.md)

## Next

For MG-066, take a fresh quiesced protected backup before coordinated developer promotion. Keep each owner's policy disabled by default and verify the live role-scoped interface, complete version 5 audit coverage and worker readiness. Managed off-host recovery under MG-067/103, the remaining lifecycles and the broader release gates remain open.
