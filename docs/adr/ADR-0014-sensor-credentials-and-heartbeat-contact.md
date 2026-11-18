# ADR-0014: Sensor credentials and heartbeat contact

- Status: Accepted; current server implementation and [local evidence](../35-sensor-credentials-and-heartbeat.md); source-session/capture/worker/UI/deployment integration pending
- Date: 2026-11-05
- Issues: MG-024/025/026/037/094; FR-002/003/004/017/018/019, NFR-002/004/006; extends ADR-0007/0009/0012

## Decision

The tenant sensor registry binds a stable sensor ID/slug to a capture segment, declared mode (`fixture`, `pcap_replay`, `live`) and optional interface. These capture bindings are immutable; a mode label is documentation, not validation of capture/analyzer support. Registration never starts capture. Live capture remains unverified/gated by ADR-0010. Admin may change the display name with a current version. All current user roles may read bounded registry summaries; only admin can create, rename, rotate or revoke.

Each sensor has at most one unrevoked credential, enforced by a partial unique PostgreSQL index. A server-created opaque bearer proof includes authenticated tenant/sensor/credential locators, 256 random bits and a domain-separated HMAC under the sensor pepper. Verify MAC before any tenant-owned lookup; then require the scoped credential row, matching stored HMAC/key fingerprint and unrevoked state. Only token HMAC and key fingerprint are persisted, never the raw proof. Sensor authority cannot access browser resources and browser cookies cannot authenticate sensor routes. Request-body IDs never select tenant/sensor.

Creation and rotation return a raw token once, after commit, with no-store. Secret-wrapped internal values prevent accidental repr logging. Rotation atomically revokes the old credential, issues a new one and increments sensor version without changing sensor identity or last heartbeat. Revoke records actor/time/bounded reason and increments version; repeat revoke at the current version is a no-op. Stale mutation versions conflict. Tokens cannot be retrieved later; response loss requires refreshing registry/version and explicit new rotation. Pepper rotation invalidates old proofs; summaries distinguish missing/mismatched key from usable credentials. Managed key recovery/rotation remains the retained production access work.

An explicitly approved retention batch can erase both stored proof fields
of a revoked credential with an eligible revocation age. Stable credential
identity and the composite foreign keys remain, preserving sensor and
evidence history. The receipt and audit are bound to the same tenant and
commit with the erasure. [Checkpoint134](../134-revoked-sensor-proof-retention.md)

## Heartbeat semantics

`POST /api/v1/sensor/heartbeat` requires the sensor bearer token; cookie CSRF/Origin authority does not apply to this machine endpoint. A required client-generated `heartbeat_id` is an idempotency key scoped by authenticated tenant/sensor. Only reviewed optional version strings, capture-state label and bounded drop/backlog counters are accepted. All are explicitly reported diagnostics, not verified packet coverage. Client clock, tenant/sensor IDs, payloads and arbitrary extensions are rejected.

The first committed receipt stores server contact time and typed diagnostic fields with a canonical request hash. The `received_at` stamp is sampled after authenticated row serialization, not claimed as network/wire arrival time. Same key/same normalized fields returns the original receipt as duplicate and does not refresh last-seen or diagnostics. Same key/conflicting fields returns 409. A valid rotated credential can recover an earlier receipt for its own stable sensor. Keep append-only receipt lineage for durable later gap/recovery evaluation; retention/idempotency horizons require MG-066 review before purge. No gap alert or timer implementation is claimed here.

Last-seen is updated only by a new authenticated committed receipt. Before first heartbeat, health is `unknown` during 180-second enrollment grace and `stale` strictly after it. After a heartbeat, age <=180 seconds is `recent`, age >180 is `stale`. Negative server-clock age is `unknown`; a new heartbeat cannot move last-seen before creation/prior receive time and fails safely while the clock is behind. These are contact/visibility states, never device health or compromise. SYS-001 episodes/worker recovery remain MG-044/091 work and must consume durable receipts without inventing evidence.

## Boundaries and transactions

Composite tenant FKs cover sensor segment, credential sensor/actors and receipt sensor/credential (including same-sensor credential binding). RESTRICT deletes preserve lineage; application interfaces never rewrite receipts. Registry operations and sensitive audit append share the existing tenant-head transaction/lock order. Sensor auth obtains that same exclusive head before row checks and heartbeat writes, serializing with rotation/revocation; function-scoped dependencies commit before success/secret response. Heartbeats are not appended to the human audit chain on every contact; typed receipt history provides their lineage.

Reuse shared committed HMAC-only rate budgets through a narrow proof-key protocol. Heartbeats permit 60 attempts/sensor/minute plus direct-peer/global infrastructure ceilings (600/6000); valid MAC is checked before database access, and revoked credentials still consume their budget. Invalid proofs perform no tenant lookup. Admin mutation budgets remain 30/minute. The machine endpoint and registry have 4 KiB body limits, safe errors and no token/request-value logging. Deployed HTTPS is mandatory under existing boundary settings. Capacity, proxy attribution, clocks, DB privileges and distributed abuse remain deployment gates.

Required tests: baseline regression; empty/prior upgrade/drift; hash-only/one-time output; token MAC/tenant/sensor/credential/key tampering; every role/current endpoint/foreign parent; cookie/bearer separation; CSRF/Origin for admin routes; rotation/revoke/concurrency/commit failure; idempotent/conflicting/reordered heartbeat receipts; exact grace/stale/clock boundaries; rate budgets; SQL tenant/same-sensor FKs; no secret leakage. Seed, forwarder, source sessions, capture profile, durable gap alerts and real UI remain later retained work.
