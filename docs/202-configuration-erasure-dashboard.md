# Checkpoint 202 - Configuration removal in revision history

[MG-066](22-issue-backlog.md) | [FR-008/009/014/018/019 and NFR-011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Verified recovery](201-configuration-erasure-recovery.md)

The administrator starts removal from a verified retention approval for the current review. The dashboard shows the bound revision, policy, leaf counts and replay interval before opening a separate confirmation. The preview reports whether execution is available. In the isolated test workspace the administrator must explicitly confirm the reviewed scope before the browser submits one operation. A lost response exposes a receipt check for that exact operation. The browser verifies the returned scope and commitment before updating history.

Erased revisions appear in their original mapping and baseline history positions beside intact revisions. The history response retains the revision header and omits removed content. Administrators can open the durable receipt from that header after reloading. Other readers see the retained header without the operation identifier. Publication editors require a current intact revision before preparing a draft.

## Verification

- The first PostgreSQL regression reproduced HTTP 410 when an erased mapping hid its whole history page. The final run preserved erased and intact revisions and redacted the operation identifier for viewers. The first focused run passed 22 cases and reported HTTP 503 during competing removals and a dropped database connection in wire verification. The exact two failures passed together in a clean warning-strict rerun in 47.70 seconds.
- The first client compile exposed mapping draft types that still treated every history row as an intact revision. Publication and readback now require the intact variant. The final pinned run passed all 366 client tests, formatting, lint, contract parity for 107 browser operations and the production build.
- The first connected browser run recorded four passes, a desktop cold navigation timeout and a desktop setup sign-in HTTP 503. The fresh pinned run passed all six desktop and mobile cases in 1.5 minutes with zero retries. It checked explicit consent, recovery of a committed mapping removal after a dropped response, exact retained history and receipt lookup after reload, keyboard focus, overflow and Axe. Both runs cleaned their owned resources.
- Python lint and formatting passed across 386 files and strict typing passed across 188 sources. Both offline API distributions contain the five exact changed runtime modules. The light reference includes the retained header state.

## Next MG-066 increment

Verify the protected combined upgrade using the test workspace and the consolidated schema 0040 candidate while the independent inventory identity, source identity, audit lifecycle and managed recovery work continues. The writer remains scoped to the isolated test workspace pending protected rollout.
