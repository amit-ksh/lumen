# Checkpoint 128 - Recover later source approvals with PostgreSQL WAL

MG-066, MG-067, MG-103, NFR-009 and NFR-011. Base 09dd297 on
codex/mg066-retention. [Recovery guide](63-local-backup-and-restore.md),
[Portable record](127-retention-recovery-record.md) and
[ADR-0045](adr/ADR-0045-source-retention-state.md).

A physical backup can predate the source registration and its eventual
expiry approval. Forward recovery uses PostgreSQL's original committed
transactions to recover both together. The resulting database can retain
the original source, completion, policy, approving actor, audit entry and
worker progress. This avoids introducing a second writer for retention
approval state. [PostgreSQL continuous archiving and point-in-time recovery](https://www.postgresql.org/docs/18/continuous-archiving.html)

## Rehearsed procedure

Use the pinned PostgreSQL image from the test Compose file, a unique disposable
cluster, and private storage for the physical backup and WAL archive. Publish
only to loopback on unused ports. The rehearsal kept its archive volume separate
from the primary data volume. Start archiving before taking the physical backup.
Make archive publication durable and retry-safe, and verify the required
segments are present before depending on a recovery target. Keep separate
archives for independent clusters. [PostgreSQL WAL configuration](https://www.postgresql.org/docs/18/runtime-config-wal.html)

Take and verify the base backup before registering and completing the reviewed
synthetic source. Run these PostgreSQL tools as the authorized lab role inside
the isolated environment. The volatile connection environment belongs to
that lab only.

```sh
pg_basebackup -D "$MG_BASE_DIR" -X stream --checkpoint=fast --manifest-checksums=SHA256
pg_verifybackup "$MG_BASE_DIR"
```

[PostgreSQL base backup](https://www.postgresql.org/docs/18/app-pgbasebackup.html)
and [backup verification](https://www.postgresql.org/docs/18/app-pgverifybackup.html)
describe the tools and their validation scope.

Complete the source and its deterministic work. In the disposable API,
explicitly approve the retention policy and source, advance the approved run
to a recorded partial phase, and quiesce writers. Capture a portable recovery
record and keep its fingerprint separately. Create a named restore point
on the authorized database, switch WAL, and confirm the segment containing
the marker is durably present in the independent archive.

```sql
SELECT pg_create_restore_point('retention_after_approved_source');
SELECT pg_switch_wal();
```

This is a named lab marker. Use a unique name within the backup timeline.
Choose the marker and its trusted reference evidence before loss of the
primary. [PostgreSQL backup control functions](https://www.postgresql.org/docs/18/functions-admin.html)

Copy the verified base backup into a fresh isolated data directory. Mount
the original archive read-only. Use a separate copy for every recovery
attempt and leave the physical base and archive intact. Configure the lab
server with the copied data directory, the read-only archive and the target
selected above. Create recovery.signal in the copied data directory before
startup. The examples below assume the private archive is mounted at
/continuity/wal inside the recovery container.

```conf
archive_mode = off
restore_command = 'cp /continuity/wal/%f %p'
recovery_target_name = 'retention_after_approved_source'
recovery_target_timeline = 'current'
recovery_target_action = 'promote'
```

Keep the candidate application offline until it reaches the named point
and the independent record verifies its audit lineage and fences. A base-only
candidate should fail fence coverage. A candidate denied the required archive
should fail to reach the target. When the target is reached, verify the expected
records, audit chain, source expiry and worker resume. Continue the existing
access review before reopening outside the rehearsal.

## Evidence

The first harness run reached the missing-archive case but captured only Docker
log stdout. It also left the original cluster stopped during schema teardown.
The corrected harness reads PostgreSQL diagnostics from both streams and starts
the owned primary only after recovery verification to allow fixture cleanup.

In the successful isolated run, pg_verifybackup validated the pre-approval base.
The original database stayed stopped during all candidate checks. The base-only
candidate was blocked by the recovery record, and the incomplete-archive
candidate exited before the configured target. With the archive available,
PostgreSQL reached the named target. The operator's later policy revision
was outside that target. The recovered tables matched the original snapshot
exactly. The restored API saw the same run at phase 3 and the worker reached
phase 9. Exact replay returned source_expired HTTP410 before and after resume.
The audit chain verified.

Two corrected rehearsals pass in 45.37 and 45.44 seconds.
Each verifies 54 tables and 54 rows at the
target and records the same recovery results. All labeled rehearsal
containers and volumes were removed. The separate retention API and offline
recovery suite passes 24 cases in 53.05 seconds. Both developer
HTTP endpoints return HTTP200. The evidence and one-off harness are under
artifacts/checkpoint128-* and artifacts/test_checkpoint128_wal.py in the
retention worktree. Application source, runtime pins and contracts are identical
to checkpoint127.

## Next

This local synthetic rehearsal uses an independent named volume on the same host.
Production scheduling, archive-loss procedures, off-host and key-recovery
custody and any RPO/RTO assurance remain open. Recoverability depends on
retained WAL covering the selected target. Later entity retention policies
and the full application release gates remain required.
