---
name: mediguard-feature-plan
description: "Plan a new or changed MediGuard feature, including acceptance, dependency, privacy, schema, UI and ADR impact before coding."
---

# Mediguard Feature Plan

Read [AGENTS.md](../../../AGENTS.md) first. Use the repository's existing product boundaries and [execution ledger](../../../docs/implementation-state.md). Inspect Git/user work before editing. Read only the linked documents relevant to this task. Preserve the full [feature ledger](../../../docs/28-implementation-roadmap.md); completion needs observed evidence. Record actual commands/results and next issue IDs; commit each completed checkpoint as requested by the user. Existing authorization covers routine implementation, not boundary changes or external publication.

Read [scope](../../../docs/01-product-scope.md), [requirements](../../../docs/02-requirements-and-acceptance.md), [roadmap](../../../docs/28-implementation-roadmap.md) and affected ADRs. Define user outcome, priority, interfaces/data flows, acceptance/failure tests, migration/rollback/operational needs and dependency issue IDs. Preserve current commitments and show exactly where a proposed change conflicts.

New data classes, payload inspection, real data, device-side telemetry/control, clinical claims or external AI enablement retain their explicit approval/ADR gates. Do not interpret user absence as approval. Resolve ordinary engineering choices from existing authorization and document them. Use [issue template](../../../templates/issue-template.md) for implementation-ready additions.
