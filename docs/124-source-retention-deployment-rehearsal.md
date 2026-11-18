# Checkpoint 124 - Source retention deployment rehearsal

MG-066, MG-067, NFR-009 and NFR-011. Base f98851c on
codex/mg066-retention. [Lifecycle plan](mg066-retention-plan.md),
[ADR-0045](adr/ADR-0045-source-retention-state.md) and
[Settings acceptance](123-retention-settings.md).

The rehearsal uses the existing PostgreSQL test container and disposable
synthetic fixtures. The developer API and dashboard stayed available on
the accepted runtime. This checkpoint contains documentation and evidence
for the existing source, schema and UI.

## Schema cutover

An owned fixture database with a completed source was rolled back from
0022 to the accepted 0020 revision before any retention approval. The
current API readiness returned HTTP503 and the worker refused the old
schema. Additive upgrade returned readiness HTTP200, let the worker
process an existing action, and left policy version 0 with a null period.
Exact canonical comparison verified all 51 older
tables and 47 rows through downgrade and upgrade.
Alembic reports no model drift and the tenant audit chain verifies.
The separate readiness test passes in 6.61 seconds.

## Post-approval archive and resume

A real administrator approved one reviewed source and the existing worker
advanced it to phase 3. The first rehearsal expected three aggregate
worker actions to equal three retention phases. It reached phase 2 because
the budget also serves detection. The corrected rehearsal verifies each
durable phase and uses retention priority with a one-action budget.

PostgreSQL pg_dump shares a read-only repeatable-read exported snapshot.
The 303,783-byte custom archive stays in memory. A truncated
restore fails atomically in a fresh UUID-owned test database. The valid
archive restores 54 tables and 53 rows
with exact per-table hashes. Alembic and the audit chain validate. With the
approval present, rollback refuses to remove retention state and leaves
the restored rows unchanged.

The restored API reads the original run. Exact replay returns
source_expired HTTP410. The scheduled worker resumes from phase 3 and
reaches phase 9 with one event removed. A further worker pass is idle and
exact replay still returns HTTP410. The restored audit chain verifies, the
original test snapshot is unchanged, and the owned clone is removed.
The final restore test passes in 14.29 seconds.

## Verification and next work

All 76 affected native tests pass in 282.97 seconds. Coverage includes
upgrade and guarded rollback, exact replay and forwarder halt, bounded
cleanup, concurrency and the administrator API. The two one-off rehearsal
tests and reports are under artifacts/checkpoint124-* and
artifacts/test_checkpoint124_* in the retention worktree. The existing
eight retention and 20 Settings browser journeys remain recorded in
checkpoint123.

This recovery point includes the expiry fence. Older backups can predate
the fence. Restoring one requires reconciliation of subsequent approvals
before replay or access resumes. Managed backup retention, off-host recovery
and the remaining entity policies still have their own gates.

Next, prepare the local retention promotion with verified backup, service
cutover and an absent retention policy. Retain the approved developer data
and credentials. Continue later MG-066 classes and MG-075/084/099/107/109/111
and full application release acceptance.
