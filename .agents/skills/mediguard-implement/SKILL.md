---
name: mediguard-implement
description: "Implement a selected MediGuard issue or sprint increment with contracts, migrations, security tests and checkpoint evidence."
---

# Mediguard Implement

Read [AGENTS.md](../../../AGENTS.md) first. Use the repository's existing product boundaries and [execution ledger](../../../docs/implementation-state.md). Inspect Git/user work before editing. Read only the linked documents relevant to this task. Preserve the full [feature ledger](../../../docs/28-implementation-roadmap.md); completion needs observed evidence. Record actual commands/results and next issue IDs; commit each completed checkpoint as requested by the user. Existing authorization covers routine implementation, not boundary changes or external publication.

Read the selected issue in [backlog](../../../docs/22-issue-backlog.md), requirements, architecture, affected contracts/ADRs and current tests. Select the next ready dependency in [roadmap](../../../docs/28-implementation-roadmap.md). State the increment and evidence gate, implement it, then verify it before expanding scope.

Use contracts/migrations before dependent consumers. Keep route handlers thin, domain rules deterministic and tenant access explicit. Add tests for changed domain behavior, auth/tenant negatives and meaningful failure paths; avoid tests that merely mirror code. Follow [checklists](../../../docs/25-implementation-checklists.md) and applicable domain skills below this directory. Run relevant gates and production build; distinguish failed, skipped and unimplemented checks. Update docs/traceability/risk/state, inspect staged changes for secrets and commit the finished increment. Leave unrelated user work intact.
