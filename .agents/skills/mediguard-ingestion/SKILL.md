---
name: mediguard-ingestion
description: "Build or debug MediGuard Zeek normalization, source identity, bounded ingestion, replay and forwarder checkpoint/retry behavior."
---

# Mediguard Ingestion

Read [AGENTS.md](../../../AGENTS.md) first. Use the repository's existing product boundaries and [execution ledger](../../../docs/implementation-state.md). Inspect Git/user work before editing. Read only the linked documents relevant to this task. Preserve the full [feature ledger](../../../docs/28-implementation-roadmap.md); completion needs observed evidence. Record actual commands/results and next issue IDs; commit each completed checkpoint as requested by the user. Existing authorization covers routine implementation, not boundary changes or external publication.

Read [data contracts](../../../docs/06-data-contracts.md), [sensor spec](../../../docs/08-sensor-zeek.md), ADR-0004 and [ADR-0009](../../../docs/adr/ADR-0009-ingestion-and-evaluation-correctness.md). Source session belongs to credential-derived tenant/sensor. Validate manifest/stable record identity and reject conflicting key reuse; UID alone cannot identify a fresh replay.

Enforce byte limits before parsing, finite decimal timestamps/counters, duplicate-key rejection, nullable optional fields and an explicit metadata allowlist. Commit events and durable jobs together; return indexed outcomes only after commit. Checkpoint only a contiguous durable prefix; malformed-line quarantine keeps offset/hash/reason, never original input. Test partial UTF-8 lines, rename/truncate rotation, response loss, 413 split, 429 backoff, auth halt, disk full and restart. Read [strict profile ADR](../../../docs/adr/ADR-0010-strict-metadata-sensor-profile.md) before Zeek changes; never claim live/version support without recorded runtime verification.
