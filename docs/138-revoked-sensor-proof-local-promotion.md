# Checkpoint 138 - Revoked sensor proof retention on the developer demo

[MG-066](22-issue-backlog.md), MG-067 and [NFR-009/NFR-011](02-requirements-and-acceptance.md). The shared developer API, light dashboard and continuous detection worker now run on `0024_credential_retention`. The deployment fast-forwarded to `dc6f42f`, which preserved the independent E2E guide and the application code verified in the [isolated rehearsal](137-schema0024-cutover-rehearsal.md).

## Backup and cutover

The cutover verified the identities of the existing loopback developer processes and stopped only their service trees. A quiesced snapshot produced a 299,288-byte archive. Same-user DPAPI protected it, altered ciphertext failed decryption, and an owned test database restored all 55 original tables, 549 rows and 201 indexes exactly. The probe database was removed. The schema0024 migration preserved historical sensor proof values and retention policy revisions, all historical indexes, sequences and extensions. The new period and erasure markers were null, the receipt table was empty, and Alembic found no drift. Version 3 verification passed against the migrated snapshot.

The API, worker and dashboard restarted in 34.12 seconds including backup and migration. All 13 doctor checks passed. The worker reported `idle_supported`. The three verified MediGuard containers and mounts, three private files, and the Git stash were preserved.

## Live acceptance

On desktop and mobile, an administrator saw the disabled **Revoked sensor proof retention** policy, a 40px key icon, zero eligible rows and no approval action. The editor closed with Escape and restored focus. The receipt lookup was available. A viewer saw no Settings entry and received HTTP 403 from the preview. Both roles signed out in each device profile. Axe reported zero violations and neither layout overflowed its viewport.

The live check sent zero retention mutations. Version 3 recovery verification after the browser check found a valid audit and zero credential receipts or erasures. The policy remained disabled. The owned lab recorded [erasure and exact heartbeat replay](137-schema0024-cutover-rehearsal.md) and [WAL restore](135-revoked-sensor-proof-recovery.md). Developer promotion did not approve a cleanup.

The [E2E guide](e2e-testing-guide.md) now describes the live panel, disposable-lab approval and version 3 restore checks. Ignored promotion, backup and browser evidence is under `artifacts/checkpoint138-*` in the developer checkout. The one-off drivers are in the retention worktree's ignored artifacts.

## Next

MG-066 continues with an explicit lifecycle for heartbeat receipts and authentication rate buckets. Review their current authorities and evidence dependencies before selecting cleanup semantics. Managed off-host recovery under MG-067/103 and broader integration and release gates remain open.
