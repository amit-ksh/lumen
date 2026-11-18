# Checkpoint 125 - Source retention on the local developer application

MG-066, MG-067, NFR-009 and NFR-011. Promotion source 5c13037 on main.
[Rehearsal](124-source-retention-deployment-rehearsal.md),
[Lifecycle plan](mg066-retention-plan.md) and
[ADR-0045](adr/ADR-0045-source-retention-state.md).

## Local acceptance

The dashboard at http://127.0.0.1:3001 and API at http://127.0.0.1:8000
use schema0022. Administrators can open Settings and review Source
retention and synthetic sources. Policy starts at version 0 with no
period. A policy and separately reviewed source approval are required
to start cleanup. The live test leaves both retention tables empty.

The promoted runtime matches the code used for the earlier PostgreSQL,
browser, contract and production-build checks. The integration resolved
one documentation conflict by preserving the developer handoff history.
It added no dependency or runtime difference relative to the rehearsed
source.

## Backup and cutover evidence

The confirmed PostgreSQL18.7 developer database contains the approved
synthetic lab. A read-only exported snapshot and pg_dump produced a
same-user DPAPI archive. Decryption reproduced the archive and rejected
corrupted ciphertext. A fresh owned database on the existing test server
restored all 52 tables and 538
rows exactly, and its audit chain verified. The restored clone was removed
and the protected archive remains private. The final quiesced snapshot
matched the rehearsed archive.

The first archive attempt applied an audit row lock inside the read-only
snapshot. Verification was moved to the exact restored copy. The second
attempt used a file size limit above the existing private-file bound and
was rejected. The successful run uses the established 2 MiB limit.

Only the verified developer processes were stopped for cutover. Schema
0020 upgraded additively to 0022. Every historical row except the version
marker, every historical index, and existing sequences matched the final
snapshot. Alembic reports no drift. The audit chain is valid. The existing
Docker containers, three private file hashes and Git stash match their
preserved baselines.

The first Next.js render took longer than the startup window. The
automated recovery then timed out while attempting to stop that process,
before any database downgrade. Both original promoted HTTP listeners
subsequently returned HTTP200. They were retained, and the new worker
started and reached its idle-ready state. All 13 developer checks now pass.

## Browser verification and next work

The live administrator saw disabled retention, opened the policy review,
closed it with Escape and regained focus. Axe reported zero violations.
The live viewer had no Settings entry and received HTTP403 from the policy
route. Both signed out. The checks issued no retention mutations. Reports
are under artifacts/checkpoint125-* in the developer checkout.

This is local availability and default-disabled acceptance. The disposable
lab provides expiry, retry and restore evidence. Older-backup reconciliation,
later MG-066 lifecycle policies, off-host recovery, MG-075/084/099/107/109/111
and full application release acceptance remain open.
