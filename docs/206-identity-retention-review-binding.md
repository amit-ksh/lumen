# Checkpoint 206 - Bind an exact identity retention review

[MG-066](22-issue-backlog.md) | [FR-008/009/014/019 and NFR-011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Identity periods](205-identity-retention-periods.md)

An administrator's identity review returns a versioned SHA-256 fingerprint once its enabled period has an authoritative age basis. The fingerprint binds the owned identity, complete current policy row, UTC clock and deadline, replay state, retained row commitment and the sorted reviewed fixture catalogue. A review can retain the same fingerprint across the age deadline. Approval must evaluate the current age separately.

The device row set covers its mapping and baseline histories, baseline peer relationships and leaves, configuration approvals and erasures, related segments and source fences, retained network evidence and typed alert and incident edges, and device audit history. The source row set covers its registration and completion proofs, finalized clock, batches, results, events, identity candidates, detector work and window evidence, ordinary retention, the linked positive expiry and removal journal, and source audit history. Ephemeral lease tokens are excluded.

PostgreSQL collects the typed rows in the same statement as the owned identity and review summary. It sorts the row fingerprints in canonical byte order under UTC and caps the input at 50,001 rows. A scope above 50,000 rows reports the observed dependencies and an unavailable fingerprint. The response exposes the scoped review and fingerprint only. Later consent must recompute the exact review inside its write transaction.

## Verification

- The first real PostgreSQL case reached the identity review and found the missing binding. The initial ten warning-strict cases passed in 55.80 seconds. They cover exact changes within unchanged dependency categories, replay closure, deadline stability and the bounded-review response.
- The final warning-strict native run passed 11 PostgreSQL cases in 88.45 seconds. It verifies stability under catalogue reordering, invalidation after a catalogue content change, preservation of policy and authority boundaries, and both real identity response variants across all 108 browser operations.
- All six desktop and mobile cases passed in 1.2 minutes with zero retries and owned cleanup. The browser rejects an identity mismatch and a schema-valid fingerprint inconsistent with disabled timing. It displays the live checked fingerprint after approval of an identity period and removes it when that period is disabled. Keyboard, Axe and viewport checks, all 366 client tests, ESLint, formatting, generated contract parity and the production build passed.
- Python lint and formatting passed across 392 files, and strict typing passed across 190 source files after aligning the SQLAlchemy selectable annotations. Both pinned offline API distributions contain the exact three changed API modules.

## Next MG-066 increment

Record exact administrator consent under the tenant writer lock. Verify elapsed time, current dependency protections and an unchanged review before writing typed approval and audit receipts. Carry stable inventory and replay references through verified recovery before any content removal. Shared promotion, additional identity classes, audit lifecycle and managed recovery under MG-067/103 remain open.
