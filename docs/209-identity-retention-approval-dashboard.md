# Checkpoint 209 - Administrator identity retention approval in the dashboard

[MG-066](22-issue-backlog.md) | [Retention decision](adr/ADR-0045-source-retention-state.md) | [Consent API](207-identity-retention-consent.md) | [Recovery evidence](208-identity-approval-recovery.md)

Devices and Settings expose the administrator review for an archived device or a completed synthetic source. The review identifies the same eligible scope the tenant-locked approval transaction checks. The confirmation shows the identity, policy version, period, clock, deadline, exact fingerprint and unique operation ID. It requires an explicit checkbox and records consent for the reviewed metadata. The existing light layout, accessible dialog and archive Hugeicon remain the entry point.

The review returns the current approval match and latest approval for the owned identity. The browser checks an independent receipt against the operation, identity, tenant, recorded timing and reviewed fingerprint. It can recover the same receipt after a lost response or a page reload without another POST. An earlier receipt stays visible when the policy changes. Audit sequence orders approvals even when their clocks match. If another administrator records a newer approval during reconciliation, the original receipt remains available and the administrator can return to the current review. Server checks continue to protect ambiguous device evidence and unfinished source cleanup.

## Verification

- A warning-strict PostgreSQL test reproduced the missing approval discovery field. The updated real wire matrix passed against all 110 generated browser operations in 74.61 seconds.
- The typed client passed 368 tests, including contradictory discovery and receipt responses, stale intent and viewer refusal. Python lint and formatting passed across 328 files and strict typing passed across 192 sources.

- The final warning-strict PostgreSQL selection passed 17 cases in 190.00 seconds, including same-clock approval ordering, protected device evidence, both source cleanup paths, and generated wire parity.
- Six corrected desktop and mobile cases passed in 59.9 seconds with no retries and owned cleanup. They verify the archived-device confirmation, active-device guard, viewer denial, focus and accessibility, and exact recovery after one committed source approval and a lost response. The initial browser run stopped on a test locator and console encoding error. The corrected locator and UTF-8 run reached the intended behavior.
- Final Python and dashboard lint, formatting, generated contract parity, strict typing, and the production build passed. The pinned offline wheel and source distribution contained both exact changed API modules.
- The staged authored-file secret scan reported zero findings. Staged whitespace and checkpoint links verified.

## Next MG-066 increment

Implement an approval-keyed removal preview. Preserve historical device and source UUIDs, typed audit links, original archive and completion clocks, and replay fences. Device profile scrubbing needs an explicit retained header. Freeze the existing review projection before adding a marker so old device consent remains verifiable. Source positive-evidence proofs bind the complete source row. Keep that projection and the retained replay lineage intact while evaluating any further minimization. Bounded removal, audit lifecycle, managed recovery and protected promotion remain open.
