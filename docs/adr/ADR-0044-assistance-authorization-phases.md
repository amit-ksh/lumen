# ADR-0044: Assistance authorization phases

- Status: Accepted local design and implementation; native scope verified across runs
- Date: 2026-11-17
- Issues: MG-074; FR-021; NFR-003/004/005/006
- Extends: ADR-0040/0042

Use a non-yielding authenticated preparation dependency that completes its normal
transaction before asynchronous assistance. Reuse the existing authentication
generator through the standard contextmanager adapter and the same role checks.
Use a fresh existing-auth transaction after assistance, compare original actor/
tenant and current evidence digest/reference map, and finish before HTTP success.
An authorization or evidence change returns no candidate. This is a concrete
consumer of the existing authority model, not a new session policy or job queue.

Explicitly recognize that reviewed preparation function in browser-operation
classification; retain negative tests for unreviewed and sensor/anonymous routes.
POST uses current Origin/CSRF and accepts no submitted evidence/provider settings.
Return only a bounded local bundle/analysis envelope. Human review/edit/save is
still the ordinary versioned investigation workflow, with no automatic note or
status change. Backend acceptance does not establish the UI or full MG-074.

Production assistance still has no provider argument; AI configuration remains
disabled. Native lock-release/revocation/change/commit cases pass in checkpoint108. This design does not approve external AI or bypass the separate live
provider, disclosure, credential, retention, timeout and release review gates.
