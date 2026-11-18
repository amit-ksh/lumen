# Checkpoint 133 - Browser session retention on the developer demo

[MG-066](22-issue-backlog.md), MG-067, [NFR-009 and NFR-011](02-requirements-and-acceptance.md). Promoted source `b2f76c7` to the developer checkout after the [isolated cutover rehearsal](132-schema0023-cutover-rehearsal.md). The dashboard at http://127.0.0.1:3001, API at http://127.0.0.1:8000, and detection worker run on schema `0023_browser_session_retention`.

## Backup and cutover

The initial preflight stopped before any service change because the HTTP helper shadowed its imported module. Correcting the helper let preflight complete. The cutover stopped only the verified developer API, dashboard and worker. With the database quiesced, a read-only PostgreSQL snapshot and custom archive captured 54 tables and 537 rows. The 294,283-byte archive was protected with same-user DPAPI. An owned test database restored its original rows and verified audit, altered ciphertext was rejected, and the restore probe was removed. The restored baseline matched the final quiesced snapshot.

The additive migration preserved historical row data, all 198 historical indexes, sequences and extensions. The original policy revisions kept their prior values and the added period starts null. The session receipt table was empty, Alembic found no model drift, and version 2 recovery verification passed against the migrated snapshot. The developer branch fast-forwarded with the existing testing guide. The same three healthy Docker containers and their mounts, three private files, and existing stash were preserved. The promotion driver completed in 63.37 seconds.

## Live acceptance

All 13 developer readiness checks passed, and the worker reported `idle_supported` with zero failed work. On desktop and mobile, administrators could inspect the disabled browser-session policy, open the editor, close it with Escape with focus restored, and reach the receipt lookup. The live viewer had no Settings entry and received HTTP 403 from the session preview. Both accounts signed out on each device profile. Axe reported zero violations and the page fit the viewport. Browser test accounts used the existing synthetic lab credentials privately. The live check sent zero retention mutations. A second database verification confirmed the policy still disabled, zero session cleanup receipts and valid audit coverage after the browser test.

The developer [testing guide](e2e-testing-guide.md) now documents live inspection, isolated approvals, same-reference recovery, and the version 2 offline check. The ignored evidence is under `artifacts/checkpoint133-*` in the developer checkout. The deployment driver remains in the retention worktree's ignored artifacts. Mutating retention behavior and restore failures were exercised in the [disposable browser lab](130-browser-session-retention-settings.md) and [physical restore rehearsals](131-browser-session-receipt-recovery.md).

## Next

MG-066 continues with revoked sensor credentials and their historical references, followed by the other retained lifecycle classes. Managed off-host recovery under MG-067/103 and the existing integration and release gates remain open.
