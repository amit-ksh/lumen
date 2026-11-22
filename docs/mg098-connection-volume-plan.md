# MG-098 - Approved connection volume

The user outcome is an explainable NET-004 signal when a connection's recorded origin and response byte counters exceed the limit an administrator approved for that fictional device and capture segment. The retained identity-change rule remains under MG-081/098 and its passive-source approval. [Decision](adr/ADR-0046-approved-connection-volume.md) · [Full feature ledger](28-implementation-roadmap.md#full-retained-feature-ledger)

## Dependencies and affected code

The existing network event stores nullable 64-bit counters and the original baseline revision. Immutable policy publication, the durable worker, typed investigation evidence, source completion, replay fences and retirement recovery provide the required entry points.

| Surface | Required integration |
| --- | --- |
| Baseline storage | Nullable `connection_byte_limit`, explicit integer range, active-policy constraint and protected downgrade |
| Baseline API and dashboard | Exact decimal text, full reviewed snapshot, administrator consent, immutable history and version conflict handling |
| Rule catalog and worker | NET-004 v1 definition, DB rule allowlists, task selection from the original event policy, idempotent consequence |
| Source work and retention | Expected task set based on that event's policy, exact old-source behavior, positive evidence pins |
| Evidence and investigations | Original directional counters, limit and revision, shared predicate checks, stable grouping and human state |
| Assistance | Supported facts and citations for volume, cautious hypothesis and editable note, existing egress approval |
| Scenario and forwarder | Packaged synthetic metadata, fixed expected outcomes, replay and restart acceptance |
| Migration and release | Fresh and historical schemas, rollback guards, backup/restore, exact decimal browser contracts and live review |

## Acceptance

- Boundary tests use absent counters, zero, exact equality, one byte over, and a sum larger than signed 64-bit range. Browser values round-trip above `2**53 - 1`.
- Missing, inactive, retired and future policy and uncertain identity remain configuration or identity gaps. Counter availability never implies completeness of network visibility.
- An active publication from an older client that omits the field preserves the previous reviewed limit. Explicit null disables it. A concurrent change requires a new review through the existing expected-version check.
- An approval between two observations selects the original revision for each event. Replaying or re-evaluating an older event uses that original revision. Legacy completed sources keep their original task contract.
- All publication, evidence, filter and related-resource paths enforce roles, sessions and tenant ownership. A rejected approval or commit creates no partial policy, task, match or audit decision.
- Duplicate input, a lost response, concurrent workers and expired leases produce one evaluation and the exact expected alert membership. Human notes, resolution, assignment and retirement survive later detector work.
- The real browser presents the exact counters and limit on desktop and mobile, with keyboard and Axe checks. The normal forwarder scenario is verified through PostgreSQL and API reads.
- Recovery preserves the original volume facts and rejects missing or mismatched positive evidence. A configured limit prevents a rollback that would erase the approved fact.

## Work status

Current: [checkpoint172](172-volume-upgrade-rehearsal.md) completes the combined developer-clone upgrade/rollback qualification after the dashboard, local assistance, ordinary forwarder and encrypted volume restore checkpoints below. The remaining connection-volume milestone is protected developer promotion with initial limits disabled and live role review. MG-075 provider enablement and the retained passive identity rule remain separately gated.

[Checkpoint173](173-approved-demo-service-recovery.md) restores the stopped approved developer services and specifies the concrete protected promotion through f2d22f8. Shared schema 0030 remains current. Repeated volume capacity/resilience acceptance under MG-098/099 can proceed independently.

The entries below record the successive dependency checkpoints.

The schema 0031 foundation is verified in [checkpoint 163](163-connection-volume-policy-storage.md) on `codex/mg098-volume`. The user-approved retention implementation `33b50b4` is running on shared schema 0030, with live acceptance documented in [checkpoint 164](164-investigation-retirement-local-promotion.md) at `73d00b4`. [Checkpoint165](165-connection-volume-publication-api.md) verifies publication and readback through the normal API. Continue with original-policy task dispatch, evidence and the dashboard field under the compatibility requirements above. Full MG-098 acceptance requires the complete sequence above.


[Checkpoint166](166-connection-volume-runtime.md) adds the schema 0032 catalog and original-policy runtime with positive evidence and retirement recovery. Dashboard publication, volume presentation and filters, assistance, forwarder and physical restore remain open. Viewer evidence preserves the established counter boundary.


[Checkpoint167](167-baseline-volume-dashboard.md) adds the baseline dashboard field, copied exact decimal limits, explicit disabled consent, acknowledgement binding and original-history display. Continue with volume evidence presentation and filters, assistance, forwarder, physical restore and combined upgrade acceptance.


[Checkpoint168](168-original-volume-evidence-dashboard.md) adds original volume facts and filters, with an opt-in reviewed machine-API/worker/browser scenario. Assistance, ordinary forwarder, physical recovery and combined upgrade/promotion acceptance remain open.

[Checkpoint169](169-cited-local-volume-assistance.md) adds local cited rule/reason assistance without disclosing counters into minimized facts. Provider taxonomy review remains gated under MG-075. Ordinary forwarder, physical recovery and combined upgrade/promotion acceptance follow.

[Checkpoint170](170-volume-forwarder-acceptance.md) verifies ordinary TCP and real CLI crash/replay/rotation with exact original counters and policy references. Physical recovery and combined upgrade/promotion acceptance remain, alongside MG-075 and passive identity approval.

[Checkpoint171](171-encrypted-volume-restore.md) verifies actual encrypted PostgreSQL restoration with exact counters, original and later limits, active human history, native retirement, restored roles and direct/portable tamper refusal. The combined developer-clone upgrade/rollback rehearsal and protected promotion remain.
