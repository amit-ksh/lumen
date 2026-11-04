---
name: mediguard-detection
description: "Implement or change MediGuard deterministic rule predicates, historical evidence, event-time windows, grouping and heartbeat-gap episodes."
---

# Mediguard Detection

Read [AGENTS.md](../../../AGENTS.md) first. Use the repository's existing product boundaries and [execution ledger](../../../docs/implementation-state.md). Inspect Git/user work before editing. Read only the linked documents relevant to this task. Preserve the full [feature ledger](../../../docs/28-implementation-roadmap.md); completion needs observed evidence. Record actual commands/results and next issue IDs; commit each completed checkpoint as requested by the user. Existing authorization covers routine implementation, not boundary changes or external publication.

Read [rules](../../../docs/07-detection-and-correlation.md), scenarios and [ADR-0009](../../../docs/adr/ADR-0009-ingestion-and-evaluation-correctness.md). Preserve exact v1 failure states/threshold/window/identity requirements and explicit baseline-not-configured behavior. Snapshot mapping/baseline/rule versions. Separate severity, evidence confidence, identity confidence and time quality.

Deduplicate before counting. Use transactional durable evaluations and unique consequences; recompute eligible late-event anchors and finalize by watermark. Inject time for tests; historical fixtures never depend on today's clock. Test event order, equal timestamps, clock skew, lateness edges, concurrent workers/crash recovery, effective revisions and unresolved identity. Grouping must be bounded and cannot change human-resolved incidents. SYS-001 is a sensor visibility episode with recovery history, not a device verdict. Rule changes require a version, evidence/false-positive rationale and regression updates.
