# Checkpoint 144 - Heartbeat diagnostic retention on the developer demo

[MG-066](22-issue-backlog.md), MG-067 and [NFR-009/NFR-011](02-requirements-and-acceptance.md). The shared developer API, dashboard and continuous worker now run on `0025_heartbeat_retention`. The deployment fast-forwarded to `1784eec` after the [owned cutover rehearsal](143-schema0025-cutover-rehearsal.md).

## Protected cutover

The cutover verified the local process identities and quiesced the API, dashboard and worker. A 305,260-byte PostgreSQL archive was protected with same-user DPAPI. Altered ciphertext failed decryption. An owned test database restored the source exactly, preserving all 56 historical tables, 561 rows and 204 indexes. The test database was removed after verification.

The migration preserved historical rows including diagnostic values and policy revisions, indexes, sequences and extensions. The heartbeat duration and erasure markers were null, the new receipt table was empty, and Alembic found no model drift. Version 4 verified the migrated audit and retention state. All 13 doctor checks passed after restart. The worker reported `idle_supported` and included the new aggregate rate-bucket counter. The promotion took 35.07 seconds. The three verified project containers and mounts, three private files and existing stash were preserved.

## Live testing

On desktop and mobile the administrator saw the disabled **Heartbeat diagnostic retention** panel, a 40px pulse icon, zero eligible records, and no approval action. The editor closed with Escape and restored focus. The receipt lookup remained available. The viewer lacked Settings access and received HTTP 403 from the preview. Axe found zero violations and both layouts fit the viewport. Both roles signed out on both device profiles.

The browser check sent zero retention mutations. A post-browser version 4 check found zero heartbeat erasure receipts and markers, a disabled policy and valid audit coverage. Approved cleanup, conflicting replay and persistence were exercised in the [isolated Settings lab](142-heartbeat-diagnostic-settings.md) and [WAL restore](141-heartbeat-diagnostic-recovery.md). The [testing guide](e2e-testing-guide.md) records the separate read-only live and disposable approval paths. Ignored evidence is under `artifacts/checkpoint144-*` in the developer checkout.

## Next

MG-066 continues with owner-scoped saved-filter retention and its audit and recovery behavior. The retained investigation, evidence and configuration lifecycles, managed off-host recovery under MG-067/103 and broader release gates remain open.
