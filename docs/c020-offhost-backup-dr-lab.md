# c020 - Off-host backup lab, DR runbook and measured local RPO/RTO (F10; MG-067, MG-103; NFR-009; ADR-0056)

**Local lab only; not an agreed RPO/RTO.** Managed custody, named owners, a support and vulnerability policy and an agreed RPO/RTO are gated. See [ADR-0056](adr/ADR-0056-offhost-backup-restore-drill.md), the [runbook](dr-runbook-lab.md), [doc 63](63-local-backup-and-restore.md), [ADR-0054](adr/ADR-0054-secrets-provider.md), [ADR-0055](adr/ADR-0055-worm-audit-anchoring-lab.md) and [R-044](12-risk-register.md).

## Built

- `scripts/mg.py backup-offhost [--init-bucket-backup]`: exported snapshot shared by counts, index list, the retention recovery record and `pg_dump -Fc`; AES-256-GCM (HKDF key from an F8 ref); archive then manifest written once, with COMPLIANCE retention, to a separate versioned object-lock bucket after a posture check. Module `mediguard_api.backup` (`crypto`, `store`, `pg`, `service`, `cli`); no migration, API or UI change. The F9 SigV4 client gained only a size bound and timeout parameter.
- `scripts/mg.py restore-drill [--runs N] [--backup-id ID] [--report-file P]`: download, digest, decrypt, restore into a fresh owned `mgdrill_<hex>` database on the test server, exact count/index/revision comparison, existing recovery verifier, per-tenant chain and F9 anchor verification, p50/p95, always-drop cleanup.
- Targets limited to loopback ports 55441-55449; the dev database (55440) and main-checkout ports are refused before any connection.
- Docs: ADR-0056, the DR runbook, R-044, and a pointer from doc 63.

## Measured (local lab only; not an agreed RPO/RTO)

Machine: Intel Core i5-13420H (12 logical processors), 15.7 GB RAM, SSD, Windows 11; PostgreSQL 18.7 and MinIO RELEASE.2026-11-23 in Docker Desktop (loopback, tmpfs), the MinIO container using about 97 MiB. Dataset: synthetic, one tenant, 93 tables, 9,520 rows (9,500 chained audit events, 21 MB database, 2.10 MB archive). Anchors in these runs were modeled by the in-memory lock bucket (the real-MinIO anchor path is c019); the archive store was real MinIO.

| Measure | n | p50 | p95 |
| --- | --- | --- | --- |
| RTO, wall clock to verified (excl. cleanup drop) | 9 passing runs | 2.82 s | 2.92 s |
| Backup duration (dump, seal, upload) | 1 (9,520 rows) | 1.58 s | - |
| RPO observed at drill start (age of newest backup) | 9 | 11.9 s | 23.3 s |

The RPO row is the staleness at the moment each drill started (the drills ran about 3 s apart after one backup, so it grows); it is not a recovery objective. Under a schedule the recoverable point is the interval plus the backup duration (here about 1.6 s). Typical phase split of one run: download 0.25-0.39 s, restore 1.0-1.2 s, count/index comparison 0.2-0.4 s, recovery verifier 0.5-0.7 s, chain and anchor 0.4-0.6 s, cleanup 0.04-0.11 s. A smaller dataset (3,020 rows, 1.03 MB archive) gave RTO about 2.0 s (2 runs, too few for a percentile). The CLI path was also run end to end against a 18-row source (3 runs, RTO 1.5-1.9 s, backup 1.37 s) and its output was checked for the key, bucket credentials and database password (none present).

## Checks run

Sequential, test database on port 55441, real MinIO started for the run with the `lab-worm` profile (throwaway credentials from the environment, port 19010) and removed afterwards; no other containers were touched.

- `tests/integration/test_offhost_backup.py`: 31 passed with MinIO configured (30 passed, 1 skipped without). Covers the exact restore into a fresh owned database, latest/older backup selection, tampered archive refused before any database exists, a consistently rewritten manifest and a wrong key refused, missing archive/manifest/outage, overwrite attempt, anchor after restore (behind the newest anchor, tampered anchor, anchors without a store), cleanup on restore failure and on an unexpected error, the owned database context, refusal to drop non-owned names, refusal of 5432/55432/55440/other ports, secrets never in output or logs, crypto bounds, bucket posture, loopback-only endpoint, percentile, and a real-MinIO round trip including a refused delete of the locked version and a wrong-key refusal.
- Regression: `test_audit_anchors.py` and `apps/api/tests/test_anchor_store.py` with the new client parameters: all pass (63 passed together with the new file). `ruff format --check` and `ruff check` clean for the changed paths; `mypy apps/api/src` shows no finding in `backup/`.
- `tests/test_local_tasks.py::test_web_task_passes_the_configured_port_without_selecting_another` fails on a call-argument pin (`env` kwarg); it does not involve this change.

## Risks and follow-ups

[R-044](12-risk-register.md). Follow-ups: managed custody and a second site, key custody/rotation/escrow, named owners and an on-call, retention policy, support and vulnerability policy, an agreed RPO/RTO with periodic drill evidence, streaming dumps beyond 512 MiB, a worker-managed schedule and an alert on backup age.
