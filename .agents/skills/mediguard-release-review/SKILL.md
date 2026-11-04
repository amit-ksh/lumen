---
name: mediguard-release-review
description: "Review MediGuard security and release readiness against actual code, threat controls, scans, migrations and acceptance evidence."
---

# Mediguard Release Review

Read [AGENTS.md](../../../AGENTS.md) first. Use the repository's existing product boundaries and [execution ledger](../../../docs/implementation-state.md). Inspect Git/user work before editing. Read only the linked documents relevant to this task. Preserve the full [feature ledger](../../../docs/28-implementation-roadmap.md); completion needs observed evidence. Record actual commands/results and next issue IDs; commit each completed checkpoint as requested by the user. Existing authorization covers routine implementation, not boundary changes or external publication.

First pass is read-only. Read [threat model](../../../docs/10-security-threat-model.md), privacy, risk, [test strategy](../../../docs/15-test-strategy.md), release and [quality gates](../../../docs/26-ci-cd-and-quality-gates.md). Inspect code and actual reports for session/CSRF/RBAC, tenant/foreign-parent isolation, sensor auth/replay, pre-parse limits, XSS/SQL injection, logging, capture scope, evidence lineage, audit concurrency, AI egress, dependencies/secrets/images/SBOM and restore.

Report prioritized actionable defects with exact file/line, failure path, impact, fix and verification. Separate confirmed defects, uncertain assumptions, unrun checks and genuinely inapplicable controls. Never certify compliance or call a scaffold production-ready. Preserve scanner findings and release blockers. After separately authorized fixes, rerun affected checks and update evidence without erasing prior failures.
