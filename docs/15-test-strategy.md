# 15 — Test Strategy and Verification Plan

## Test pyramid

- Unit: normalization, schemas, predicates, fingerprints, tenant helpers, audit hashing.
- Integration: API + PostgreSQL + migrations + forwarder; Zeek fixture to event; alert to incident workflow.
- E2E: browser login, inventory, alert review, note/status update, baseline approval.
- Security: auth, authorization, tenant isolation, injection, bounds, secrets, sessions/CSRF.
- Performance/reliability: large replay, duplicate replay, forwarder restart, DB restart, provider failure.

## Required backend tests

- Validation: missing/invalid endpoint fields, bad timestamp, negative counters, port range, oversized batch/body.
- Auth: absent/invalid/revoked sensor token, wrong role, expired session.
- Tenant: cross-tenant IDs and filters return no data and cannot mutate.
- Identity: static match, no match, ambiguous match and effective-date transition.
- Ingestion: duplicate batch, partial failure, retry, malformed line, rotation/checkpoint.
- Detection: every rule and near miss from `docs/07-detection-and-correlation.md`.
- Incident: status transition, notes, reopen, history preservation.
- Audit: valid chain, altered row fails verification, actor/resource fields correct.

## Required frontend tests

- Accessible navigation/focus.
- Empty/loading/stale/error/unauthorized/no-coverage states.
- Observed strings safely rendered (XSS fixtures).
- Role-based UI is not the authorization boundary.
- Baseline forms validate and explain rejected changes.

## Sensor/forwarder tests

- Fields/optional values for pinned Zeek release.
- Partial final JSON line and log rotation.
- API outage/retry/backoff.
- Restart from checkpoint.
- Duplicate sends.
- Invalid record quarantine and safe diagnostics.

## AI tests (P1)

- Hostname/metadata prompt injection.
- Unsupported claims rejected.
- Hallucinated device/IP/port rejected.
- Provider unavailable/timeout/rate limit.
- Oversized/invalid output schema.
- AI cannot invoke prohibited action or alter severity/status.
- No payload, secret, PHI or real-data fields in provider request.

## Traceability convention

Use IDs in test names when practical: `test_FR006_duplicate_batch_is_idempotent`, `test_NET001_unapproved_peer_creates_alert`, `test_TH005_cross_tenant_incident_read_denied`. Maintain `docs/traceability-matrix.md`.

## Release gate

- All P0 requirements pass.
- No open Critical/High security defect affecting demo data or tenant boundaries.
- No accepted P0 risk without owner and rationale.
- Clean install/startup verified.
- Synthetic demo script passes twice, including duplicate replay.
- Demo limitations visible.
- Dependency, secret and container scans reviewed; SBOM generated.
- Known issues and capture limits documented.
