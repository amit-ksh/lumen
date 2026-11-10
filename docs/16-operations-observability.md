# 16 — Operations, Logging and Observability

## Health endpoints

- `/health/live`: process running; no dependency details.
- `/health/ready`: API reaches required DB and schema/migrations are compatible.
- Sensor status: based on last authenticated heartbeat and configured stale threshold.
- Forwarder health: last successful send, checkpoint age, retry/dead-letter counts where available.

Do not expose sensitive internals in public health endpoints.

## Structured logs

Include timestamp, level, service, environment, request ID, safe actor/sensor ID, tenant ID where appropriate, operation and outcome. Never log passwords, tokens, cookies, authorization headers, secrets, raw packet data or unrestricted evidence payloads.

## Minimum metrics

- accepted/rejected/duplicate event counts;
- ingest batch size and processing duration;
- forwarder lag, checkpoint age and retry count;
- sensor heartbeat age/stale transitions;
- detection counts by rule/severity;
- DB pool saturation/errors;
- API latency/error rate;
- dead-letter count;
- audit verification failures.

Metrics labels must be bounded. Do not use IPs, hostnames, device IDs or arbitrary values as high-cardinality labels.

## Operational alert separation

Operations alerts concern MediGuard service health (API/DB/forwarder/audit). Security alerts concern observed network metadata. Keep them distinct in UI and reporting.

## Backup and recovery

[Checkpoint63](63-local-backup-and-restore.md) is the verified local encrypted
snapshot/clone runbook. It records exact all-table recovery, atomic failed
restore, corruption rejection, actual role/API/audit checks and owned cleanup.
DPAPI CurrentUser requires the same Windows account; managed/off-host recovery,
secret recovery, retention, owners and agreed RPO/RTO remain required.

Document encrypted PostgreSQL backup and credential storage. Define RPO/RTO before pilot, not as invented MVP targets. Test restore. Document included/excluded DB entities and treat Zeek temporary logs/fixtures under separate retention rules.

A healthy MediGuard API does not prove the sensor sees every relevant segment. Product health and network observation coverage are separate states.
