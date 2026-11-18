# Checkpoint 132 - Schema0023 cutover rehearsal

[MG-066](22-issue-backlog.md), MG-067, [NFR-009 and NFR-011](02-requirements-and-acceptance.md). Rehearsed source `6d9f334` on the retention branch. The shared developer runtime stayed on schema0022.

The rehearsal verified the developer database identity, PostgreSQL 18.7, and the synthetic seed marker. It exported a read-only, repeatable-read snapshot and captured a 294,283-byte logical archive in memory. The archive passed a same-user DPAPI round trip and rejected altered ciphertext. Only the encrypted archive was written to a private ignored directory.

A fresh UUID-named database on the existing test server restored the archive in one transaction. All 54 tables, 537 rows and 198 indexes matched the snapshot before validation writes. The rehearsal verified the new API refused readiness on schema0022 and the worker returned `migration_required`.

The additive upgrade preserved all historical rows and indexes, sequences and extensions. The new session receipt table was empty and all session retention durations were null. Alembic found no drift. Before any policy or cleanup approval, downgrade exactly reproduced the baseline and re-upgrade reproduced the same preservation checks. The readiness sequence was HTTP 503, 200, 503, 200 across those transitions.

The new worker ran on the upgraded schema. Administrator, analyst and viewer login and workspace reads worked with the restored synthetic accounts. The administrator saw disabled session retention. Analyst and viewer preview requests returned HTTP 403. In the clone only, the administrator enabled session retention and removed an expired session. Repeating the same approval returned its exact receipt, the offline checker verified one receipt, and the audit chain remained valid. Downgrade then refused to discard the receipt or its policy history.

The rehearsal took 13.7 seconds and removed the owned database by verified identity. All 13 readiness checks passed against the shared developer services after the run. Evidence is in the retention worktree under `artifacts/checkpoint132-cutover-rehearsal.json` and `artifacts/checkpoint132-cutover-rehearsal.py`. The [Settings browser evidence](130-browser-session-retention-settings.md) and [physical recovery evidence](131-browser-session-receipt-recovery.md) apply to the rehearsed source.

## Next

Integrate the existing developer testing-guide commit with the retention branch. Before promotion, quiesce only the verified developer processes, verify a fresh protected backup against the quiesced snapshot, apply schema0023, and confirm the live API, worker and browser with session cleanup disabled. Verify that the shared policy, receipts, private credentials and existing Docker volumes match their expected state. MG-066's later entity classes, MG-067/103 managed recovery and broader release gates remain open.
