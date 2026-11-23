# Checkpoint 198 - Bounded configuration removal preview

[MG-066](22-issue-backlog.md) | [FR-008/009/014/018/019 and NFR-011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Dashboard approval](197-configuration-retention-dashboard.md)

An administrator can request a read-only removal plan for a configuration approval. The API verifies the original receipt and audit digest, then rechecks the approved policy, publication, successor, retained evidence, active sources and reviewed fixture catalogue under the existing tenant lock. A stale or ineligible approval can still be read from history. It cannot produce a current removal plan.

The plan contains the exact kind, revision and policy, the original half-open selection window if present, counts for up to 100 baseline peers and 100 services and a versioned digest. The digest binds the approved operation, original selection window and complete revision snapshot. The response omits the original rationale and address or policy contents. Repeated reads keep the same digest while the underlying facts stay the same. The route uses the administrator investigation read budget and rejects caller-supplied scope. Approval and preview leave all original content and replay authority available.

## Removal design

- Keep a permanent minimal header at the original revision identity and version. Preserve parent, tenant, publication order, state, effective interval and audit provenance. A real PostgreSQL test shows that deleting a retired baseline revision makes an older active version eligible during the retired interval. The future erased state must be represented explicitly in browser and runtime contracts.
- Remove one revision's content in a bounded transaction. For a baseline, remove all service rows before peers, then clear the rationale, connection-volume limit and content counts. For a mapping, clear address, configured confidence and rationale. Keep existing typed foreign keys and fail closed if another retained reference appears. Use a separate explicit human confirmation, operation identifier, typed removal receipt and minimized audit to bind the exact preview and resulting erased state. Receipt and content changes must commit together.
- Install the original selection-window fence in the same transaction. Serialize source registration, ingestion and removal on the existing tenant lock, and verify the applicable worker and reader boundaries before enabling erasure. Newly reviewed fixture input overlapping an erased window must be refused for that tenant and segment before any event can be admitted, even if the catalogue changes after removal. A revision that never had a selection window requires no source-window fence. Preserve existing accepted evidence, source identity and replay receipts.
- Extend direct and portable recovery to verify the original approval, content commitment, sanitized header, absence of removed leaves, exact fence and audit receipt together. Cover erasure with a new format and preserve pre-erasure format 12 verification for matching historical snapshots. Add a guarded downgrade and encrypted restore proof. Handle backup expiry and database media separately.

## Verification

- The first PostgreSQL run reproduced HTTP 404 on the missing administrator route. The final configuration suite passed 28 real PostgreSQL cases in 164.57 seconds. It checks scope, exact consent, stable plans, changed policy and content, newly overlapping reviewed input, backwards clock, selector fallback and unchanged recovery state. The real HTTP wire test passed in 29.75 seconds with all 105 browser operations covered.
- All 363 typed client tests passed. Pinned formatter, lint and production build passed. Ruff lint and formatting passed across 381 files and strict mypy passed across 187 sources. Both offline distributions contain the two byte-identical changed runtime modules.

## Next MG-066 increment

Implement the additive erased-state and receipt storage and the source admission fence. Verify constrained tenant and approval bindings, unchanged reads for existing revisions and compatible upgrades before adding removal execution. Configuration removal, inventory and source identity, audit lifecycle, managed recovery and shared promotion remain open.
