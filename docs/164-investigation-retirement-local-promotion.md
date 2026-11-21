# Checkpoint 164 - Investigation retirement on the local demo

[MG-066/067](22-issue-backlog.md) · [FR-016/018/019 and NFR-009/011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

## Protected promotion

The user explicitly approved the protected promotion through `33b50b4` on 21 November 2026. The developer checkout at `D:/personal/apps/mediguard` now runs schema `0030_investigation_erasure`. The API, dashboard and continuous worker restarted after their verified process trees were quiesced. [Upgrade rehearsal](161-investigation-retirement-upgrade-rehearsal.md) · [Original evidence recovery](162-retirement-network-evidence-recovery.md)

The fresh 327,697-byte logical archive passed the DPAPI round trip, ciphertext corruption check and exact restore on an independently owned test database. The upgrade preserved all 61 historical tables, 620 rows and 215 indexes, sequences and extensions. The new retirement table was empty. All historical investigation periods were null. Alembic found no model drift.

The three existing container identities, mounts and running states, three private configuration and delivery files, and Git stash were preserved. The SIEM receiver stayed in its prior stopped state. All 13 doctor checks passed after restart. The worker reported zero failed work and its supported rule set. The protected promotion took 61.04 seconds.

## Availability

Administrators can inspect **Settings**, **Closed investigation retention**, and can open an investigation's separate retirement review. The investigation policy starts disabled. The dialog describes the removal scope and requires explicit approval. The original receipt remains available from Settings after an approved case leaves the active list. Approval, cancellation, exact retry, response loss and physical restore have their disposable acceptance evidence. [Dashboard workflow](160-investigation-retirement-dashboard.md) · [E2E guide](e2e-testing-guide.md#investigation-holds)

## Live acceptance

Three roles signed in on each of desktop and mobile. All 18 typed investigation views loaded, covering manual, network and sensor cases. The six administrator retirement reviews matched the server timing and disabled period. Hold dialogs and policy dialogs cancelled with keyboard focus restored. Retirement headings received focus and their 40 px archive icons rendered correctly.

The two Settings reviews showed the disabled policy, an unchecked enable control and an unknown-operation lookup returning HTTP 404. The 12 analyst/viewer case checks denied both retirement review and receipt reads, and their UI omitted the retirement action. Axe reported zero violations in the exercised administrator review screens. Every checked view fit its viewport.

All six sessions signed out. The browser blocked business mutations and observed zero attempts. Version 7 direct and portable recovery checks verified audit continuity before and after the browser journey, with zero retirements, zero hold revisions and a disabled investigation period.

The eight investigation-retirement milestones now have local acceptance, including the shared promotion. Later MG-066 record classes and full release gates continue independently.

The staged whitespace check passed, all 29 changed local Markdown links resolved and the local secret scan found zero findings across all eight checkpoint documents.

## Next

MG-066 still includes positive evidence, configuration/identity and audit history lifecycles. MG-067/103 managed recovery and the broader release gates remain open. Separate MG-098 work is on `codex/mg098-volume` at `32a4a95`, with the schema 0031 storage prerequisite verified and rule integration pending.
