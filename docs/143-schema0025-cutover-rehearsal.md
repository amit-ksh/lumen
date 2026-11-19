# Checkpoint 143 - Schema0025 cutover rehearsal

[MG-066](22-issue-backlog.md), MG-067 and [NFR-009/NFR-011](02-requirements-and-acceptance.md). The rehearsal ran the [Settings candidate](142-heartbeat-diagnostic-settings.md) against an owned clone of the synthetic schema0024 developer database.

A read-only repeatable-read snapshot verified the synthetic seed identity and audit chain. PostgreSQL produced a 305,260-byte logical archive. The private archive passed a same-user DPAPI round trip and rejected altered ciphertext. An owned test database restored it in one transaction and matched all 56 original tables, 561 rows and 204 indexes.

Schema0025 preserved historical rows, indexes, sequences and extensions. Existing heartbeat diagnostics and policy facts matched, the added markers and policy duration were null, and the new receipt table was empty. Alembic found no drift. Pre-approval downgrade exactly reproduced the original snapshot. Re-upgrade repeated preservation checks. API readiness returned 503, 200, 503 and 200, and the worker refused the old revision before running on schema0025.

All three human roles signed in. Analyst and viewer requests to the preview and receipt routes received HTTP 403. The administrator saw the disabled default and then authorized a cleanup in the clone. The other retention periods kept their values. The original heartbeat receipt replayed with its original timestamp, a conflicting replay returned 409, and the latest diagnostics were preserved. Version 4 verified one receipt and one marker. Audit verification passed and downgrade refused to discard the recorded approval.

The rehearsal took 13.19 seconds and removed its owned clone by verified identity. Private evidence and the driver are in the retention worktree's ignored `artifacts/checkpoint143-*` paths. The shared developer runtime stayed on schema0024. [WAL rehearsal](141-heartbeat-diagnostic-recovery.md)

## Next

[Checkpoint144](144-heartbeat-diagnostic-local-promotion.md) records the coordinated schema0025 promotion and its quiesced encrypted backup. Heartbeat retention remains disabled. MG-066's later entity classes, managed recovery under MG-067/103 and broader release gates remain open.
