---
name: mediguard-audit
description: "Audit the MediGuard repository and iterate its implementation plan when reviewing readiness, dependencies or conflicting requirements."
---

# Mediguard Audit

Read [AGENTS.md](../../../AGENTS.md) first. Use the repository's existing product boundaries and [execution ledger](../../../docs/implementation-state.md). Inspect Git/user work before editing. Read only the linked documents relevant to this task. Preserve the full [feature ledger](../../../docs/28-implementation-roadmap.md); completion needs observed evidence. Record actual commands/results and next issue IDs; commit each completed checkpoint as requested by the user. Existing authorization covers routine implementation, not boundary changes or external publication.

Inspect tracked/untracked files, manifests/locks, migrations, tests, available commands and running project services before proposing changes. Read the charter, scope, requirements, architecture, sprint/backlog and relevant ADRs. Separate observed implementation from documentary intent.

Review in bounded passes: feature/requirement coverage; data/security/concurrency correctness; operations/UI/failure recovery. For every conflict record its source, decision or unresolved gate, issue, dependency and acceptance test. Map every FR/NFR and retained P1/P2 feature. Update [audit](../../../docs/27-repository-audit-and-plan.md), [roadmap](../../../docs/28-implementation-roadmap.md), risks/ADRs/traceability as affected. Default to planning-only; additional explicit environment or implementation requests may proceed after the audit. Do not equate repeated desk review with independent assurance or a zero-defect guarantee.
