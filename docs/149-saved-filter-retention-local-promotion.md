# Checkpoint 149 - Saved-filter retention on the developer demo

[MG-066 and MG-067](22-issue-backlog.md) · [NFR-009 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

The shared developer API, web dashboard and continuous worker run on `0026_saved_filter_retention`. The deployment fast-forwarded to `aa1b039` after the [isolated cutover rehearsal](148-schema0026-cutover-rehearsal.md). The integration commit retains the expanded E2E guide from `f5fac1e`.

## Protected migration

The cutover matched and quiesced the verified local services. A fresh 311,009-byte PostgreSQL archive passed a same-user DPAPI round trip, rejected altered ciphertext and restored exactly in an owned test database. The migration preserved all 57 historical tables, 566 rows and 207 indexes, sequences and extensions. Alembic found no model drift and the three owner retention tables started empty.

All 13 doctor checks passed after restart. The worker reported `idle_supported` with zero failures and zero supported jobs outstanding. The promotion completed in 66.94 seconds. The three project containers and mounts, three private files and the existing Git stash were preserved.

## Live acceptance

On desktop and mobile, viewers saw the personal retention panel in Alerts and Incidents, and analysts and administrators saw it in Network events. Each signed-in account received its own policy and preview with version 0, a disabled period and zero eligible filters. Viewer event-filter requests returned HTTP 403.

The panel used a 36px Hugeicon. Escape closed each editor and returned focus to the trigger. Receipt lookup was visible, no batch approval action appeared, and Axe reported zero violations. Each tested view fit its viewport. All six sessions signed out.

The browser sent zero retention mutations. Version 5 recovery rechecked the full live audit and found zero personal policy revisions, cleanup receipts or erasure markers. Approved removal and reply-loss recovery have separate [browser lab evidence](147-saved-filter-retention-ui.md) and [physical WAL evidence](146-saved-filter-recovery.md). The [E2E guide](e2e-testing-guide.md) includes both the live inspection and disposable approval paths.

## Next

For MG-066, verify the investigation graph and define explicit closure and hold eligibility before implementing removal. Retained evidence, versioned configuration and audit lifecycles remain open, along with managed off-host recovery under MG-067/103 and broader release acceptance.
