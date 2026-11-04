# Codex Prompt 01 — Implement a Sprint Increment

Implement the selected MediGuard sprint/issue. Read `AGENTS.md`, sprint plan, linked issues, requirements, architecture, ADRs, data contracts, threat model and tests before editing.

Process:
1. Confirm starting repo state and current tests.
2. Break work into small vertical tasks and name affected files/modules.
3. Implement contracts/migrations before dependent UI when appropriate.
4. Add unit, integration, security and regression tests alongside code.
5. Run relevant checks and report exact commands/results; never claim unrun checks.
6. Update issue status, traceability, docs, risk register and ADRs as needed.

Respect agentless-only MVP, Zeek metadata only, synthetic-only data, no payload, server-derived sensor/tenant identity, tenant-scoped access, deterministic detection, no device control or clinical advice. Do not add unplanned integrations or microservices.

At completion report changed files, requirements met, tests run, limitations, remaining risks and next issue IDs.
