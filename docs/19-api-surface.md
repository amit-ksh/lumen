# 19 — API Surface and Endpoint Plan

FastAPI OpenAPI is the contract source. Exact route spelling can change during implementation but endpoints/semantics must remain documented.

## Authentication

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/rotate-session`

Implemented authentication and user routes are recorded in [authentication evidence](33-authentication-and-access.md) and generated `/openapi.json`. Remaining routes below are plans until their evidence lands. Login requires configured Origin; authenticated mutations also require the session-bound CSRF header. Bearer/query credentials and body tenant/role overrides confer no authority.

## Users (admin)

- `GET/POST /api/v1/users` (UUID keyset cursor, maximum 100)
- `GET/PATCH /api/v1/users/{user_id}` (PATCH requires current `version`)
- `POST /api/v1/users/{user_id}/revoke-sessions`

Role or active-state changes revoke sessions atomically with the audit event; the last active administrator cannot be removed. Password changes/recovery and the broader resource lifecycle remain later work.

## Devices and baselines

Inventory server routes are implemented and verified in the [inventory checkpoint](34-inventory-and-static-identity.md). Baseline/peer routes remain planned. Additional implemented inventory surfaces:

- `GET/POST /api/v1/capture-segments`, `GET /api/v1/capture-segments/{id}`
- `POST /api/v1/devices/{id}/archive` (inventory archive, never a device action)
- `GET/POST /api/v1/device-mappings`, `GET /api/v1/device-mappings/{id}`
- `GET/POST /api/v1/device-mappings/{id}/revisions` (immutable history; publication requires current version)

- `GET/POST /api/v1/devices`
- `GET/PATCH /api/v1/devices/{device_id}`
- `GET /api/v1/devices/{device_id}/peers`
- `GET /api/v1/devices/{device_id}/baseline`
- `POST /api/v1/devices/{device_id}/baseline/peers`
- `PATCH/DELETE /api/v1/baseline/peers/{baseline_peer_id}`

## Sensors and ingestion

Registry/token/heartbeat routes are implemented in the [sensor checkpoint](35-sensor-credentials-and-heartbeat.md); Zeek ingestion below is still planned. Added `GET/PATCH /api/v1/sensors/{sensor_id}`. Registry mutations require admin session/Origin/CSRF; rotate/revoke require current version and rationale. Heartbeat requires the separate sensor bearer and per-sensor UUID nonce, returning only a post-commit accepted/duplicate receipt. Contact summaries do not establish capture coverage.

- `GET/POST /api/v1/sensors`
- `POST /api/v1/sensors/{sensor_id}/rotate-token`
- `POST /api/v1/sensors/{sensor_id}/revoke-token`
- `POST /api/v1/sensor/heartbeat` (sensor auth; sensor derived from token)
- `POST /api/v1/ingest/zeek/connections` (sensor auth; bounded batch)

## Events, alerts and incidents

- `GET /api/v1/events`, `GET /api/v1/events/{event_id}`
- `GET /api/v1/alerts`, `GET /api/v1/alerts/{alert_id}`
- `GET /api/v1/incidents`, `GET /api/v1/incidents/{incident_id}`
- `POST /api/v1/incidents/{incident_id}/notes`
- `PATCH /api/v1/incidents/{incident_id}/status`

## Dashboard and audit

- `GET /api/v1/dashboard/summary`
- `GET /api/v1/audit-events` (admin)
- `GET /api/v1/audit/verify` (authenticated/admin or internal; never public)

## Optional AI

- `POST /api/v1/incidents/{incident_id}/investigation-summary` (feature-flagged; analyst role)

## API requirements

Missing P0 surfaces are tracked by MG-090/MG-094: sensor-auth source-session registration, admin user lifecycle/session revocation, settings allowlist, mapping revisions/inventory archive, incident create/attach/reopen/assignment and baseline revision publish/retire. Use optimistic concurrency, reasoned mutations and no-store one-time-token responses. Audit verification GET is read-only; requesting a verification job uses POST. Ingestion implements indexed transactional outcomes from ADR-0009. Freeze exact spelling in generated OpenAPI during implementation.

Every endpoint declares role and tenant scope. IDs are opaque; user-supplied IDs never confer access. Lists are paginated/capped. Mutations validate state transitions and write audit in same transaction where feasible. Ingestion response reports accepted/duplicate/rejected counts without echoing secrets/raw sensitive request. Use request IDs and safe error codes.
