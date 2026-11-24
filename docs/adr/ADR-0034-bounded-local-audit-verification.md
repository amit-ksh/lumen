# ADR-0034: Bounded local audit reads and verification

- Status: Accepted; local verification recorded in checkpoint 58
- Date: 2026-11-09
- Issues: MG-056/062/094; extends ADR-0007/0012/0017

Use tenant-admin cookie authorization for audit list/detail and read-only local
chain verification. Reuse existing signed cursors bound to actor, tenant,
purpose and filters; sequences are canonical decimal strings rather than
JavaScript numbers. Pages descend by unique tenant sequence. Typed projections
expose only existing minimized audit metadata. Malformed rows fail unavailable,
while a readable row alone makes no integrity claim.

GET verification does not append an audit event, create a job or rewrite history.
Use the existing shared head lock through transaction completion, retain the
canonical hash encoding and cap verification at 10,000 entries. Report verified,
invalid or incomplete as separate discriminated results. Exceeding the bound
is incomplete. Report the locked head and check time, not a perpetual integrity
badge. Sequence gap, hash mismatch and head mismatch are invalid. Missing head
already prevents authentication and remains unavailable; do not weaken that
boundary to return a verification badge. SQL/lock failures are unavailable.
Bound queries and verification request rates. Read-only authenticated
transactions set three-second SQL / one-second lock deadlines before resolving
identity's database rows, after cryptographic locator validation. Invalid
locators must still fail before any SQL. Authorization itself locks the head/
session/user. This fixes
the real HTTP lock-wait reproduction without changing mutation locks/authority.

The result checks the current local chain only. It cannot independently rule out
privileged full rewrite or a consistent tail/head rewrite. Asynchronous larger
verification and independent anchoring remain retained dependencies. This does
not add evidence classes, external destinations, clinical advice or device
control. No migration or existing audit encoding change is needed.

## 10 November extension: protected writes

[Checkpoint62](../62-mutation-authorization-deadlines.md) reproduces the same
pre-route wait for protected mutations. Apply the existing three-second SQL/
one-second lock policy to read and write authorization after locator validation,
before the first tenant/head/session/user query. Lock modes/order, current role,
expiry/version/revocation, transaction and audit rules remain unchanged. A failed
lock returns safe unavailable and rolls back before any domain consequence.
Invalid locators still execute no SQL. This is bounded failure, not a promise of
capacity or freedom from contention; measured load acceptance remains required.

## Audit epoch preview

[Checkpoint 214](../214-audit-epoch-preview.md) reuses the locked local verification and its shared budget for a proposed age-based prefix. Stop at the first sequence after the server-clock cutoff. Only a verified chain yields a prefix. Bound linked-history counts by the same tenant and prefix. Keep audit and policy rows and portable verification compatible. Separate exact approval and recovery are required before sealing or compacting a prefix.

## Exact audit epoch seal

[Checkpoint 215](../215-audit-epoch-seal.md) approves an exact verified prefix in the test profile by binding the tenant, original observed head, reviewed age, bound, prefix anchor and exact linked identity proof. Store the seal and its typed audit event atomically in the tenant writer transaction. Recovery checks the original predecessor and recalculates the recorded prefix and linked membership. The application continues to verify from genesis with the existing bound. Physical retention, release enablement and independent anchoring require separate qualification.
