---
name: mediguard-environment
description: "Prepare or diagnose the MediGuard pinned Windows/WSL/Docker developer environment, locked dependencies and local quality commands."
---

# Mediguard Environment

Read [AGENTS.md](../../../AGENTS.md) first. Use the repository's existing product boundaries and [execution ledger](../../../docs/implementation-state.md). Inspect Git/user work before editing. Read only the linked documents relevant to this task. Preserve the full [feature ledger](../../../docs/28-implementation-roadmap.md); completion needs observed evidence. Record actual commands/results and next issue IDs; commit each completed checkpoint as requested by the user. Existing authorization covers routine implementation, not boundary changes or external publication.

Read [setup](../../../docs/05-environment-setup.md), [ADR-0011](../../../docs/adr/ADR-0011-development-and-session-topology.md), manifests/locks and [state](../../../docs/implementation-state.md). Inspect existing runtimes, services, ports and Docker contexts before changes. Keep the current workspace and user installations; prefer project-local tools and the existing Docker Desktop engine.

Use exact supported versions, locked/frozen installs and actual health/build checks. Keep .env ignored and examples secret-free; validate runtime config and fail on placeholders. Separate local/test DB names and preserve volumes. Provide doctor/help and executable commands only for implemented capabilities; pending migrations/seed/replay must report not implemented rather than succeed. Never reset DBs, volumes, capture interfaces or install competing daemons to hide a setup failure. Record actual versions, checks, blocked prerequisites and safe next issue.
