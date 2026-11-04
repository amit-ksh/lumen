# 24 — Open Decisions and Assumptions

Resolve when needed; do not block the first vertical slice on enterprise decisions.

| ID | Question | Working assumption | Resolve by |
|---|---|---|---|
| OD-001 | Is there an existing partially implemented repo? | Inspect and preserve viable choices | Sprint 0 |
| OD-002 | Which exact Zeek release/image? | Pin after reproducible validation | Sprint 3 |
| OD-003 | Which synthetic PCAP source/generator? | Internally generated synthetic fixture; Zeek JSONL fallback | Sprint 3 |
| OD-004 | Does demo need live capture? | No; replay default, live optional | Demo freeze |
| OD-005 | Is a QNX VM/device available? | Optional traffic source only | If readily available |
| OD-006 | Which AI provider/model? | None by default; provider reviewed before enablement | Sprint 7 |
| OD-007 | Customer deployment target? | Not selected | Before pilot architecture |
| OD-008 | Target jurisdictions/legal roles? | India context only; no classification assumed | Before real-data pilot |
| OD-009 | Required retention period? | Configurable; no universal legal duration | Before pilot |
| OD-010 | Commercial tenancy model? | DB/API tenant scope day one; single-tenant demo UX | Before commercialization |
| OD-011 | OCSF or ECS first? | Neither in MVP; adapter-ready canonical schema | Post-MVP |
| OD-012 | DNS logs needed? | No for MVP | After privacy review |

## ADR triggers

Create/update ADR before changing agentless decision; adding device control; enabling payload capture; collecting new personal/health data; external AI egress; changing event identity/dedupe; changing tenancy/auth; swapping Zeek/Suricata; active network scanning; or claiming standards/regulatory conformity.
