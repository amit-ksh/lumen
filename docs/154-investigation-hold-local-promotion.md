# Checkpoint 154 - Investigation holds on the local developer demo

[MG-066 and MG-067](22-issue-backlog.md) · [FR-016, FR-018, NFR-009 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

The local developer API, dashboard and continuous worker run on `0027_investigation_holds`. The deployed source is `85062e431cfc15a2a1b92ea0cf140c15391fcef4`. The integration commit includes the E2E guide from `7a6065c`. The protected restore rehearsal preceded the coordinated upgrade. [Rehearsal](153-schema0027-cutover-rehearsal.md)

## Protected migration

Matched the three local service process trees to the developer checkout and quiesced them. A fresh 320,615-byte logical archive passed a Windows DPAPI round trip, rejected altered ciphertext, and restored exactly in a disposable database. The upgrade preserved all 60 historical tables, 584 rows and 213 indexes, sequences and extensions. Alembic found no drift. The hold table started empty.

The cutover completed in 75.50 seconds. All 13 doctor checks passed after restart. The worker reported `idle_supported` with zero failures and no supported jobs outstanding. The three existing containers and mounts, three private files and Git stash were preserved.

## Live verification

Three roles signed in on each of desktop and mobile. All 18 typed case views loaded across manual, network and sensor investigations. The six administrator reviews showed hold revision zero, resolution and age basis, and a 36 px Hugeicon. Escape closed each approval dialog and returned focus to its trigger. A missing receipt returned HTTP 404. The 12 analyst and viewer checks returned HTTP 403 on the hold and receipt endpoints, and their browser views sent zero hold requests.

All six sessions signed out, and the browser sent zero business mutations. Axe reported zero violations in the six administrator reviews, and every tested view fit its viewport. Version 6 recovery verified the live audit prefix before and after the browser checks and confirmed zero hold revisions and zero active holds. Consent, applying decisions, exact retries, refused writes, and physical restore have separate disposable evidence. [Browser lab](152-investigation-hold-ui.md) · [Recovery lab](151-investigation-hold-recovery.md)

## Next

MG-066 continues with the separate closed-investigation expiry policy and its evidence dependency review. Positive evidence, versioned configuration and audit lifecycle work remain open. Managed off-host recovery under MG-067/103 and broader release acceptance still apply. [E2E testing guide](e2e-testing-guide.md)
