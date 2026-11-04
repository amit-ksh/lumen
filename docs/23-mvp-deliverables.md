# 23 — MVP Deliverables and Demo Acceptance

## Product deliverables

- Working MediGuard dashboard.
- FastAPI backend with PostgreSQL persistence and migrations.
- Zeek `conn.log` JSON ingestion and authenticated forwarder.
- Sensor registry and heartbeat.
- Three fictional device profiles with static lab mapping.
- Baseline peer/service management.
- NET-001, NET-002, NET-003 and SYS-001 detections.
- Alert/incident workflow with notes and status.
- Tenant-scoped auth/authorization and audit trail.
- Synthetic scenario fixtures and repeatable demo script.
- AI investigation assistant only if optional P1 work completes without compromising core acceptance.

## Engineering deliverables

Requirements/traceability; architecture/ADRs; environment setup and `.env.example`; migrations and seed; API OpenAPI docs; unit/integration/scenario/security/E2E tests; CI checks/dependency and secret scans/SBOM; threat model/privacy/risk docs; runbook/backup-restore note/known limitations; release notes/deployment guide.

## Required demo evidence

- Clean environment setup.
- Synthetic fixture processed through Zeek or clearly labelled fixture-mode path.
- Each network rule fires in its intended scenario and normal baseline does not.
- Duplicate replay produces no duplicate events/alerts.
- Sensor stale warning is explained as lost visibility, not compromise.
- Analyst note/status change recorded in audit.
- UI shows identity confidence and capture scope.
- No payload/PHI in repo or demo store.

## Non-deliverables

QNX agent/process telemetry; formal certification report; production hospital deployment; clinical device emulation/validation; auto-isolation/blocking/remediation; CMMS/NAC integration.

## Final acceptance checklist

- [ ] P0 requirements pass.
- [ ] Every MVP rule has positive and negative tests.
- [ ] Clean setup, migrations and synthetic seed verified.
- [ ] API/web run from documented interface.
- [ ] Sensor auth/rotation/revocation work.
- [ ] Duplicate ingestion is idempotent.
- [ ] Tenant isolation tests pass.
- [ ] Alert facts reference evidence.
- [ ] Incident notes/status are audited.
- [ ] Sensor visibility limitations shown.
- [ ] Synthetic-only data verified.
- [ ] No process-level/clinical claims in UI/docs/demo.
- [ ] Scans reviewed; no unresolved critical defect.
- [ ] SBOM generated; known issues documented.
