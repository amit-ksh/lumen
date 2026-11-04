---
name: mediguard-scenario
description: "Author deterministic synthetic MediGuard detection scenarios and expected events, alerts, near misses and replay behavior."
---

# Mediguard Scenario

Read [AGENTS.md](../../../AGENTS.md) first. Use the repository's existing product boundaries and [execution ledger](../../../docs/implementation-state.md). Inspect Git/user work before editing. Read only the linked documents relevant to this task. Preserve the full [feature ledger](../../../docs/28-implementation-roadmap.md); completion needs observed evidence. Record actual commands/results and next issue IDs; commit each completed checkpoint as requested by the user. Existing authorization covers routine implementation, not boundary changes or external publication.

Read [detection spec](../../../docs/07-detection-and-correlation.md), [scenario catalogue](../../../docs/09-simulator-scenarios.md) and [ADR-0009](../../../docs/adr/ADR-0009-ingestion-and-evaluation-correctness.md). Specify scenario ID, fictional topology/segment, source mode/version, stable session/record keys, injected clock and exact expected events/alerts/non-alerts.

Use reserved documentation addresses and .test/.invalid names. Hand-authored Zeek-shaped fixtures are labelled fixture mode, not Zeek-generated. Include positive/near-miss/boundary, unknown/ambiguous identity, duplicate/reordered replay and tenant cases. Test actual predicates, including watermark/finalization and baseline effective periods. Update catalogue and traceability. Keep network behavior benign and omit patient values, payloads and real captures.
