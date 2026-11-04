# Codex Prompt 00 — Repository Audit and Implementation Plan

Act as principal engineer for MediGuard. Before changing files, inspect repo, git status, architecture, package manifests, migrations, tests and running commands. Read `AGENTS.md` and relevant docs.

Produce:
1. Current-state inventory of apps/services/dependencies/tests/commands.
2. Gap analysis against P0 requirements in `docs/02-requirements-and-acceptance.md`.
3. Dependency-ordered implementation plan mapped to `docs/21-sprint-plan.md` and IDs in `docs/22-issue-backlog.md`.
4. Conflicts/risks that need ADR updates.
5. Safe project-environment plan, including Windows WSL2 when relevant.

Do not implement yet. Do not suggest a new product direction. Keep accepted agentless architecture. Do not remove existing work. Ask only if a choice blocks safe implementation; otherwise document a low-risk assumption.
