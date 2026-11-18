# Checkpoint 137 - Schema0024 cutover rehearsal

[MG-066](22-issue-backlog.md), MG-067 and [NFR-009/NFR-011](02-requirements-and-acceptance.md). The isolated rehearsal used candidate `afa5ef7` and the synthetic developer database on PostgreSQL 18.7. The developer app remained on `0023_browser_session_retention`.

A read-only repeatable-read snapshot checked the synthetic seed identity and audit chain. PostgreSQL produced a 299,288-byte logical archive against that exact snapshot. Same-user DPAPI protected the archive on disk. The encrypted round trip reproduced the original bytes, and altering the ciphertext caused decryption to fail.

An owned test database restored the archive in one transaction and matched all 55 original tables, 549 rows and 201 indexes. Upgrade to `0024_credential_retention` preserved historical data and indexes, sequences and extensions. Existing sensor proof fields and policy revisions matched their original values. The new retention duration and erasure markers were null, the new receipt table was empty, and Alembic found no schema drift. Downgrade before any approval reproduced the original snapshot exactly. Re-upgrade repeated the preservation checks. API readiness returned 503, 200, 503 and 200, and the worker refused the old revision before running successfully on schema0024.

All three human roles signed in and read workspace context. Analysts and viewers received HTTP 403 for the administrator preview and receipt. The administrator saw the disabled default, then enabled it in the clone, preserving the source and browser-session durations. A synthetic sensor made contact before rotating its credential. At the one-day cutoff, the administrator approved one proof erasure. The same operation returned its original receipt. The revoked credential then received 401 and its replacement replayed the original heartbeat with its recorded timestamp. The heartbeat still referenced the historical credential row, whose proof fields were cleared. The version 3 record verified one receipt and one marker. Audit verification passed and downgrade refused to discard the approval history.

The first run used the locking audit verifier in a read-only transaction and stopped before capturing the archive. Using the verifier's read-only snapshot mode corrected the rehearsal. The final run passed in 11.91 seconds and removed its owned test database by verified identity. Private, ignored evidence is in `artifacts/checkpoint137-cutover-rehearsal.json` alongside the rehearsal script. [Settings verification](136-revoked-sensor-proof-settings.md) and [WAL recovery verification](135-revoked-sensor-proof-recovery.md) cover the same candidate behavior.

## Next

MG-066 coordinated local promotion with the policy disabled is ready after verifying the current developer service identities and taking a fresh quiesced backup. Heartbeats, rate buckets, other retained entity classes and managed recovery under MG-067/103 remain open.
