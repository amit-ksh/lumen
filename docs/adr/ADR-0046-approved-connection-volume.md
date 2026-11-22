# ADR-0046 - Approved per-connection volume detection

- Status - Accepted design for MG-098 local synthetic implementation. The schema foundation is verified in [checkpoint 163](../163-connection-volume-policy-storage.md).
- Date - 2026-11-21.
- Requirements - FR-014/018/019, NFR-003/006/009/011/012.
- Related decisions - [historical identities and rules](ADR-0009-ingestion-and-evaluation-correctness.md), [immutable baseline publication](ADR-0016-immutable-scoped-baseline-publication.md), [durable network evaluation](ADR-0024-durable-rule-tasks-and-network-matches.md), [retention lifecycle](ADR-0045-source-retention-state.md).

## Decision

Add NET-004 version 1 to detect a recorded connection whose origin and response byte counters sum to more than its explicitly approved `connection_byte_limit`. Use Python integer arithmetic for the comparison. Both counters must be present. A missing counter is unavailable evidence and produces a non-applicable outcome. Zero is a recorded value. Equality is below the trigger. The individual input counters and limit range from zero or one respectively through `2**63 - 1`. The sum may exceed that range and requires exact arithmetic.

An administrator approves the limit in the immutable baseline revision for a device and capture segment. The existing rationale, owner, approver and effective interval apply. A null limit leaves volume detection unconfigured. A retired baseline has a null limit. Existing baseline rows receive null when upgraded.

The rule requires the event's original unambiguous high-confidence static identity and active baseline. Use the baseline revision stored with the event. A later approval cannot alter older event evaluation. Create the NET-004 event task only for an event whose original revision contains a limit. The original three network tasks and NET-003 finalization remain the default source contract. Dispatch, retention completeness and source finalization must agree on that exact per-event task set. Introducing a supported rule must preserve completed historical sources.

The outcome is an investigative signal about recorded volume. Use the title **Recorded connection volume exceeded approved limit**, medium severity and high evidence confidence for the verified arithmetic predicate. Keep identity confidence and time quality separate. Group using the existing device, responder tuple, rule version and source-time bucket. New matches preserve human disposition and the registered retired-case boundary.

## Evidence and interface

The source fields already exist in the approved synthetic metadata contract. The predicate inspects their counters. It adds no application-content parser or producer. The UI must name the unit as recorded connection bytes and explain the sum of origin and response counters.

Publish and return the limit using the existing exact decimal-text convention at the browser boundary. Parse it as a validated integer for storage. Use the existing administrator baseline review, explicit consent and current-version conflict handling. In an active publication, omitting the new field preserves the limit from the expected current revision so an older caller can edit its existing fields. Explicit null disables the limit. A new baseline starts with null and an explicitly retired revision has null. The publication transaction resolves this under the existing writer lock and expected version. An unrelated edit must carry the reviewed limit. The UI shows an unset field as disabled and preserves the source value in a retry.

Administrator and analyst positive-match reads expose the original counter values and limit alongside the original baseline revision and rule version. Viewers receive the investigative signal, reason and existing bounded provenance, with null volume detail, preserving the [approved viewer evidence boundary](ADR-0028-typed-investigation-evidence.md). Positive reads and retirement recovery must validate the same predicate. Keep the source pinned while that evidence is retained. Unknown or incomplete volume evidence prevents assistance from making a volume claim. External provider enablement and disclosure gates still apply.

## Implementation sequence

1. Add a nullable bounded limit to immutable baseline revisions. Verify old rows, exact integer storage, downgrade before approval and refusal after a recorded limit.
2. Add the typed publication and read contract with tenant, role, CSRF, stale-version and exact-decimal checks. Add the approved field to the existing dashboard review.
3. Add the catalog definition and DB rule constraints. Schedule and evaluate the per-event task using the original revision. Test counter, identity, timing, replay, worker retry and concurrent completion boundaries.
4. Add original volume facts to evidence, filters, UI, assistance validation and recovery. Preserve canonical input and existing projections for older cases.
5. Add a packaged deterministic scenario and verify the ordinary forwarder, database, worker, API and browser paths. Rehearse the combined additive upgrade on an owned restored clone before any shared promotion.

The schema foundation stores the field internally. Publication and detector activation require the subsequent contracts and dependent acceptance. [Implementation plan](../mg098-connection-volume-plan.md)

## Local assistance projection

[Checkpoint169](../169-cited-local-volume-assistance.md) extends the existing closed minimized fact shape with NET-004 and its original verified reason. The server validates the original positive predicate before projecting either a viewer bundle or analyst/admin assistance. No directional counters or numeric limit enter minimized facts. The local renderer reports the original comparison and reason with alert/match/event citations and explicitly directs authorized arithmetic review to original evidence. It cannot validate a numerical claim absent from that bundle. This preserves the existing viewer and provider data boundaries without adding default fields to older canonical facts.

The Gemini adapter explicitly refuses selected NET-004 taxonomy before constructing an HTTP client, including mixed cases. Its live disclosure/conformance review remains MG-075. This gate retains optional volume assistance as planned future reviewed provider support; it grants no egress authority and does not alter the global disabled configuration.
