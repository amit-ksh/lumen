# Checkpoint 205 - Device and source identity retention periods

[MG-066](22-issue-backlog.md) | [FR-008/009/014/019 and NFR-009/011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Dependency review](204-identity-retention-review.md)

Schema 0041 records independently approved periods for archived devices and completed source identities. Both start disabled for every tenant and accept whole periods from one to 3,650 days. The existing versioned policy records the administrator and changed fields in the tenant audit chain. The migration permits an empty rollback. A stored duration or the corresponding audit history protects the policy from downgrade, including after the period is disabled.

The device clock begins at the recorded archive time. The source clock begins at finalization tied to the exact completion receipt and ordered after completion. The owned record, dependencies and latest policy come from one PostgreSQL statement. Dates use UTC and an exact 24-hour day. Future or inconsistent clocks are refused. Replay state and the retained dependencies stay visible when the period elapses. Removal requires separate exact approval.

## Verification

- The first PostgreSQL test reproduced the missing archived-device policy field. The initial implementation passed eight isolated PostgreSQL cases, including the exact archive boundary and completed-but-unfinalized source.
- The final warning-strict run passed 12 PostgreSQL cases in 135.42 seconds, including both rollback protection paths, prior configuration policy and existing retention authorization. The wire test checked real responses for the complete 108-operation browser contract.
- The first browser run passed four cases and reproduced stale timing in both open source reviews after policy confirmation. The fix refreshes the review after policy changes and source refreshes and includes the same review in recorded retention run details. The rebuilt desktop and mobile run passed all six cases in 1.3 minutes with zero retries and owned cleanup. The final cases verified independent policy approval and disable, keyboard focus, refreshed timing, the fenced-source review, Axe and viewport limits. All 366 client tests, web lint and formatting, contract parity, and the production build passed.
- Ruff lint and formatting passed across 390 files and strict typing passed across 189 sources. The pinned offline API build verified byte-identical copies of all five changed runtime modules in both distributions and the new migration in the source archive.

## Next MG-066 increment

Bind the reviewed identity and all retained dependencies to exact consent. Define the durable replay and inventory references and verify recoverability before any content removal. Audit lifecycle, additional identity classes, managed recovery under MG-067/103 and shared promotion remain open.
