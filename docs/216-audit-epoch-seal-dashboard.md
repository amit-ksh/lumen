# Checkpoint 216 - Confirm and recover an audit seal in the dashboard

[MG-056/066/067](22-issue-backlog.md) | [FR-018/019 and NFR-007/009/011/012](02-requirements-and-acceptance.md) | [ADR-0034](adr/ADR-0034-bounded-local-audit-verification.md) | [Seal and recovery](215-audit-epoch-seal.md)

Audit history offers a separate seal confirmation after an administrator requests a verified preview. The server advertises execution only on an eligible test-profile plan with neither a seal row nor a typed seal marker in the current tenant. The dialog shows the exact operation, eligible range and hash, original head and hash, dependency fingerprint and plan fingerprint. The operator must explicitly confirm the scope. The browser recomputes the plan fingerprint and checks the logged-in actor, tenant and session epoch before sending.

The browser keeps the exact pending operation in the current authenticated session. It reads the receipt independently and then fetches the typed audit entry. It checks their shared scope, original head and linked fingerprint and verifies the audit entry's receipt commitment before showing success. An unknown result exposes a receipt check that makes no further write. A fresh review after a missing receipt first checks for the original typed audit marker. If the marker is absent, it clears the pending intent and cancels any earlier preview so the operator can request a new one. Reload discovers the verified receipt through the tenant's audit history.

## Verification

- Sixteen warning-strict PostgreSQL cases passed for audit, sealing and storage. They covered the test-profile capability, invalid and incomplete chains, existing seals, one-sided audit markers and foreign-tenant isolation. The final orphan case passed again after its fixture adjustment. The separate PostgreSQL wire test passed for all 116 browser operations.
- All 376 client tests passed, including Python reference vectors for the exact plan and receipt digest. The production build and generated contract check passed. Scoped Ruff, strict mypy, browser test TypeScript, Prettier and zero-warning dashboard lint passed. All 24 authored paths passed the secret scan.
- The final desktop browser lab passed both cases. One case confirmed the live seal, receipt, audit entry and reload. The other simulated an unsent write and a genuine receipt 404, held an eligible preview in flight, and proved that fresh review discarded it and required a new preview. Both used isolated synthetic data. The final mobile lab passed the exact receipt recovery test after a committed response was lost and the first receipt lookup returned 404. It issued one seal POST. The connected seal tests also verified Escape, explicit confirmation, viewer 403, Axe and viewport fit. A separate standard lab passed eight existing Audit cases across desktop and mobile, including pagination, foreign-tenant refusal, preview validation and late sign-out. All three labs reported cleanup.

## Next MG-066 and MG-067 work

Rehearse the protected schema 0030-to-0044 upgrade and empty rollback on an owned encrypted restore. Verify old protections and the policy, identity, device and epoch guards. Continue managed backup recovery and qualify audit lifecycle changes with exact evidence. A separate decision covers shared promotion, execution enablement, physical compaction and MG-088 independent anchoring.
