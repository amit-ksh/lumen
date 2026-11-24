# 19 — API Surface and Endpoint Plan

FastAPI OpenAPI is the contract source. Exact route spelling can change during implementation but endpoints/semantics must remain documented.

The current full schema is checked in at `packages/contracts/openapi.json`; [MG-106 evidence](38-browser-contract-and-client.md) covers offline generation and read-only drift gates. The schema 0030 branch classifies 105 operations. Its browser transport includes 96 cookie and login operations. Client eligibility metadata does not authorize an operation or replace server role/tenant checks. Future APIs must update the generated contract alongside their own negative authorization tests.

## Investigation retirement

[Checkpoint159](159-investigation-retirement-api.md) documents the administrator eligibility review, confirmed POST and typed receipt lookup, including the exact request after response loss and errors for a changed review or approval.

## Private saved filters

Implemented server behavior and actual evidence are in
[checkpoint97](97-private-saved-filter-api.md) and ADR-0038. The real browser
consumer is implemented in [checkpoint98](98-private-saved-filter-ui.md), with
actual acceptance recorded there and in state. It checks exact ownership,
resource, version, provenance and semantic predicates before fresh list readback;
unknown outcomes require explicit review rather than mutation retry. No API,
contract or migration changes are introduced by that UI increment. Safe richer
notes remain MG-097.

- `GET /api/v1/saved-filters?resource=events|alerts|incidents`
- `POST /api/v1/saved-filters`
- `GET /api/v1/saved-filters/{filter_id}`
- `PATCH /api/v1/saved-filters/{filter_id}`
- `DELETE /api/v1/saved-filters/{filter_id}`

All routes require current user authority and scope every object by tenant and
owner. No administrator override. Events require analyst/admin; viewer alert/
incident preferences remain available. Create accepts name and a discriminated
resource/filter selection, without pagination/results. Replacement includes the
expected version; deletion carries its expected version in a JSON body. Names,
quota, canonical predicates, 8192-byte bodies, current Origin/CSRF, rate/SQL bounds
and minimized transactional audit are enforced. No automatic mutation retry.

## Authentication

- `POST /api/v1/auth/login`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `POST /api/v1/auth/rotate-session`

Implemented authentication and user routes are recorded in [authentication evidence](33-authentication-and-access.md) and generated `/openapi.json`. Remaining routes below are plans until their evidence lands. Login requires configured Origin; authenticated mutations also require the session-bound CSRF header. Bearer/query credentials and body tenant/role overrides confer no authority.

## Users (admin)

These existing routes power the actual
[user administration workspace](57-user-administration-workspace.md), under
ADR-0033. Create/access replies are checked against exact current owned account
metadata. A self-access change or self-revocation revalidates rather than reading
with revoked authority. Revoke returns only `status: ok`; there is no session
count or per-operation receipt and no automatic retry. No schema/migration change.

- `GET/POST /api/v1/users` (UUID keyset cursor, maximum 100)
- `GET/PATCH /api/v1/users/{user_id}` (PATCH requires current `version`)
- `POST /api/v1/users/{user_id}/revoke-sessions`

Role or active-state changes revoke sessions atomically with the audit event; the last active administrator cannot be removed. Password changes/recovery and the broader resource lifecycle remain later work.

## Devices and baselines

Inventory server routes are implemented and verified in the [inventory checkpoint](34-inventory-and-static-identity.md). Baseline revision routes are implemented in the [baseline checkpoint](37-baseline-publication.md). Historically attributed observed peers are implemented under checkpoint52; configured peers remain separate from observations. Additional implemented inventory surfaces:

- `GET/POST /api/v1/capture-segments`, `GET /api/v1/capture-segments/{id}`
- `POST /api/v1/devices/{id}/archive` (inventory archive, never a device action)
- `GET/POST /api/v1/device-mappings`, `GET /api/v1/device-mappings/{id}`
- `GET/POST /api/v1/device-mappings/{id}/revisions` (immutable history; publication requires current version)

[Checkpoint 55](55-static-identity-administration.md) and
[ADR-0031](adr/ADR-0031-server-record-time-for-static-mappings.md) add omitted or
null `effective_from` to mapping create/publication requests: resolve it to the
same authoritative server record time persisted in the immutable revision.
Responses remain concrete and unchanged. Explicit aware scheduling, no backdate,
exclusive expiry, current version, stable binding, tenant/role/CSRF and atomic
audit gates remain. Resolved invalid intervals return 422; regressed domain
record clocks return 503 without a partial write. No new endpoint or migration.
The browser reviews full mapping and immutable capture documentation, checks
fresh scope and verifies acknowledgements against owned metadata/history. These
write APIs have no operation receipts and uncertain outcomes never auto-retry.

- `GET/POST /api/v1/devices`
- `GET/PATCH /api/v1/devices/{device_id}`
- `GET /api/v1/devices/{device_id}/peers` (original retained observed metadata; checkpoint52)
- `GET /api/v1/baselines` (bounded UUID cursor; optional device/segment filters)
- `GET /api/v1/devices/{device_id}/baseline?capture_segment_id=UUID` (current effective context)
- `GET /api/v1/devices/{device_id}/baseline/revisions?capture_segment_id=UUID` (bounded version cursor)
- `GET /api/v1/baselines/{baseline_id}/revisions/{revision_id}` (complete approved snapshot)
- `POST /api/v1/devices/{device_id}/baseline/revisions?capture_segment_id=UUID` (admin publication/retirement)

Baseline publication replaces conceptual direct peer PATCH/DELETE with immutable complete snapshots under ADR-0016. `expected_version` is zero initially, then the current publication version; owner/rationale/effective times, explicit peer/service arrays (maximum 100 each) and state are validated. Body size is capped at 256 KiB; header/history/list pages at 100. Active empty policy is explicit, while missing/retired/expired context is a gap. All roles read approved configuration, only admin publishes with Origin/CSRF and the shared mutation budget. No HTTP backdating, approval-actor/tenant override or historical mutation is offered. UI draft editing still needs implementation.

## Sensors and ingestion

The existing registry/token routes power the actual
[sensor administration workspace](56-sensor-administration-workspace.md) under
ADR-0032. Full scope/name/version review precedes mutations. Exact current owned
metadata is read before one-time delivery; raw tokens never enter list/detail
caches or browser storage. Lost responses require metadata review and explicit
new rotation. These routes have no operation receipt and are never auto-retried.
No endpoint, generated schema, heartbeat predicate or migration changed here.

Registry/token/heartbeat routes are implemented in the [sensor checkpoint](35-sensor-credentials-and-heartbeat.md). Reviewed source/ingestion/completion routes are implemented in checkpoints [40](40-reviewed-source-sessions.md), [42](42-durable-metadata-ingestion.md) and [43](43-source-completion-watermarks.md); native/live registration remains gated. Added `GET/PATCH /api/v1/sensors/{sensor_id}`. Registry mutations require admin session/Origin/CSRF; rotate/revoke require current version and rationale. Heartbeat requires the separate sensor bearer and per-sensor UUID nonce, returning only a post-commit accepted/duplicate receipt. Contact summaries do not establish capture coverage.

- `GET/POST /api/v1/sensors`
- `POST /api/v1/sensors/{sensor_id}/rotate-token`
- `POST /api/v1/sensors/{sensor_id}/revoke-token`
- `POST /api/v1/sensor/heartbeat` (sensor auth; sensor derived from token)
- `POST /api/v1/ingest/zeek/connections` (sensor auth; bounded batch)

SYS-001 internal timers/receipt jobs and sensor investigation records are
implemented in [checkpoint 47](47-durable-sensor-visibility.md), with finite and
continuous operator worker commands. Typed browser reads are now implemented in
[checkpoint 50](50-typed-investigation-read-api.md). Complete human lifecycle and
manual create/attach are implemented in [checkpoint 51](51-human-investigation-workflow.md);
the real analyst UI remains MG-050/053/054/057 work.

## Events, alerts and incidents

Normalized event list/detail are implemented under
[ADR-0027](adr/ADR-0027-authorized-evidence-reads.md) and
[checkpoint 48](48-normalized-event-read-api.md). Analyst/admin cookie authority
is required; viewer and machine bearer cannot read raw metadata. Closed filters,
100-row maximum, half-open observed-time bounds and user/tenant/filter-bound
HMAC cursors apply. Int64 counters and exact decimal milliseconds are strings;
source/receive/snapshot times and stored historical identity stay separate.
Raw input and accepted credential references are excluded. Typed alert/incident
reads and human/manual mutations below are implemented; full analyst UI acceptance
remains required.

- `GET /api/v1/events`, `GET /api/v1/events/{event_id}`
- `GET /api/v1/alerts`, `GET /api/v1/alerts/{alert_id}`
- `GET /api/v1/alerts/{alert_id}/evidence`
- `GET /api/v1/alerts/{alert_id}/failure-snapshots`
- `GET /api/v1/alerts/{alert_id}/incidents` (actual typed automatic/manual links)
- `GET /api/v1/devices/{device_id}/peers` (historical attributed endpoint groups)
- `GET /api/v1/incidents`, `GET /api/v1/incidents/{incident_id}`
- `GET /api/v1/incidents/{incident_id}/alerts`
- `POST /api/v1/incidents` (create a manual human investigation)
- `POST /api/v1/incidents/{incident_id}/alerts` (manual-only explicit attachment)
- `GET/POST /api/v1/incidents/{incident_id}/notes`
- `PATCH /api/v1/incidents/{incident_id}/status`
- `POST /api/v1/incidents/{incident_id}/reopen`
- `GET/PATCH /api/v1/incidents/{incident_id}/assignment`
- `GET /api/v1/incidents/{incident_id}/history`
- `GET /api/v1/investigation-assignees` (analyst/admin active directory)

Alert details and nested reads require `kind=network|sensor`; incident parents
also support `kind=manual`. All three
browser roles may read the explicit investigative projections; full normalized
event metadata remains analyst/admin-only. Lists/parents/cursors/queries/rates/
SQL are bounded and tenant scoped. Network source clocks and sensor receipt/
recovery clocks remain distinct. Original NET-003 snapshots retain five stored
witnesses; inapplicable rules are explicit and missing required evidence fails
safe unavailable. Required constant-kind union validation remains strict in
both generated types and runtime validators; see ADR-0028/checkpoint 50.

[ADR-0029](adr/ADR-0029-human-investigation-workflow.md) defines current
analyst/admin writes, current session/CSRF/Origin, required operation UUIDs and
strict expected versions. Exact retries return the original acknowledgement;
changed intent or competing versions conflict. Human state, audit, receipt,
history and notes/attachments commit together. Resolution requires a reason;
reopen is explicit. Manual attachment never moves automatic membership. Notes
store immutable normalized text plus a required persisted body_format marker
(plain_text or markdown) under [ADR-0039](adr/ADR-0039-safe-formatted-investigation-notes.md)
and [checkpoint99](99-safe-note-format-api.md). AddNote requests default to
plain_text when the marker is omitted. Plain canonical intent bytes remain
identical to prior releases; Markdown binds its format into the intent. Changing
format on the same operation conflicts. Existing notes remain literal plain text;
no automatic content-based conversion occurs. The4000-character/16000-byte limit
is unchanged; note pages cap at50, other workflow pages at100. The actual formatted
composer/preview/rendering is the next UI increment; API acceptance alone does not
complete richer notes or MG-097. Human history orders by
version and exposes a labelled registration-state anchor and related note/alert
references. All roles read approved notes/history and the selected assignee's
minimal profile; viewer cannot browse the directory or mutate. Success reports
the applied version and server record time; refetch current state after an ack.
Writes additionally share 30/user and 300/tenant requests per minute. Missing or
inconsistent workflow evidence fails safely; no prior human history is invented.

## Dashboard and audit

- `GET /api/v1/dashboard/summary`
- `GET /api/v1/audit-events` (admin; maximum 100; descending sequence; signed cursor)
- `GET /api/v1/audit-events/{event_id}` (admin; current tenant only)
- `GET /api/v1/audit/verify` (admin; bounded read-only local verification)

[Checkpoint 58](58-audit-read-and-verification-api.md) / ADR-0034 implements these
audit dependencies. Pages optionally filter exact action, resource type/UUID and
actor UUID. Cursors bind tenant, current actor, purpose and filters. Sequence and
head values are decimal strings. Explicit minimized metadata fields are required
on the wire; malformed rows return safe unavailable, never raw stored contents.
Lists/details alone make no integrity claim.

The real [audit workspace](59-audit-workspace.md) uses these unchanged contracts.
Tenant/selected record, exact sequence/order/filter and result coherence are
checked before cache/display. Verification is explicitly requested, never run
automatically on navigation. Last requested time/head/bound/count remain visible
with the local-assurance caveat; failed reads hide the previous result. Native
disclosures keep optional tools compact. This adds no HTTP operation or mutation.

Verification accepts only `max_entries` in 1..10,000 (default 10,000), holds the
shared head lock and returns a distinct verified, invalid or incomplete variant,
with checked count, bound, head/hash and check time. Exceeding the limit is
incomplete, not tampering or success. Missing head prevents authentication and
remains unavailable; sequence gaps, changed hashes or head mismatch are invalid.
No GET appends, rewrites, repairs history or creates a verification job. Results
are local-chain-only and cannot exclude privileged consistent rewrites without
an independent anchor. Larger asynchronous verification remains retained work.
Audit reads share the 120/user / 600/tenant evidence budget; verification also
caps at 6/user / 30/tenant per minute. Protected read transactions set three-
second SQL / one-second lock deadlines before authorization locks. Mutation
authority and lock order are unchanged. SQL/lock failure is safe HTTP503.

The selected monitoring reads under ADR-0030/checkpoint 52 are implemented;
final increment acceptance is recorded in the state ledger. Dashboard summary
rejects all query parameters and separates retained counts/contact/identity/time
from unverified coverage. Device peers accept owned optional capture segment and
half-open source-time filters; selected group pages cap at 100. Reverse alert
membership requires `kind=network|sensor` and uses real automatic/manual links,
never an inferred incident search. Both page types bind cursor actor/tenant/
parent/filter/purpose. All three roles may read these projections; raw events
remain analyst/admin-only. Event filters additionally accept strict optional
`origin_port`/`responder_port` in 0..65535. Existing absent-port cursor bindings
remain unchanged. Selected monitoring shares the 120/user and 600/tenant per
minute evidence budget and three-second transaction-local SQL deadlines.

## Workspace presentation and settings

- `GET /api/v1/workspace/context` (all current tenant roles; minimal label/context)
- `GET /api/v1/settings` (admin; label with inherited/configured provenance)
- `PATCH /api/v1/settings` (admin; closed expected-version label approval)

[Checkpoint60](60-workspace-settings-contract.md) and ADR-0035 separate cosmetic
preferences from registration identity and runtime settings. All query parameters
are rejected; PATCH accepts only version0..2147483647 and normalized label1..100,
with a4096-byte body cap. Minimal context omits approval actor/time, origin and
version. Admin reads distinguish inherited version0/null actor/time from a real
override. No-op preserves version and provenance; stale/concurrent changes return
409. Mutation and minimized `settings.updated` audit commit together. Responses
are no-store; reads share the120/user,600/tenant budget and writes30/admin/minute.
SQL/lock deadlines and authorization use existing tenant/session rules. Immutable
boundary facts report current readiness. Settings update accepts only workspace
label and version. The separate administrator retention routes are described below.
Other runtime configuration and enablement gates remain in effect.

[Settings UI/shared header](61-workspace-settings-ui.md) consumes these contracts
without changing the API. Tenant/scope/provenance validation precedes caching;
approval binds a fresh version and exact acknowledgement plus both readbacks.
Unconfirmed writes never retry. All-role header caches contain minimal context
only, with no administrator approval metadata. Actual acceptance is in state.

## Completed synthetic source retention

[Checkpoint122](122-retention-admin-api-and-scheduling.md) implements the following tenant administrator
operations on the isolated branch. All responses use the standard no-store
browser boundary and minimized error envelope.

| Method and path | Contract |
|---|---|
| GET /api/v1/retention-policy | Current approval or version 0 with a null period and approval details |
| PATCH /api/v1/retention-policy | Expected version, explicit 1 to 3650 days or null, reviewed rationale |
| GET /api/v1/retention-candidates | Up to 100 tenant sources, UUID keyset cursor, completion time and associated run ID |
| GET /api/v1/retention-candidates/{source_id} | Current eligibility reason, policy version and available completion and age evidence |
| POST /api/v1/retention-runs | Approved source intent with an operation UUID and the reviewed policy version |
| GET /api/v1/retention-runs/{run_id} | Scoped run phase, status, version, timestamps and observed deletion counters |
| POST /api/v1/retention-runs/{run_id}/retry | Explicit retry of a failed run with the current exact version |

Reads share the investigation budget of 120 per user and 600 per tenant per
minute. Mutations share the 30 per administrator per minute budget and require
Origin and CSRF checks. Mutation bodies have a 4096-byte cap. Versioned run
recovery and bigint counters use canonical decimal strings. The worker keeps
lease credentials internal. Workspace context reports the policy state without
administrator approval details. A configured period allows explicit review.
The worker advances only an approved run. Later retention domains and
developer rollout remain open.

## Optional AI

- `POST /api/v1/incidents/{incident_id}/investigation-summary` (feature-flagged; analyst role)

## API requirements

The existing baseline API powers the actual
[approval workspace](54-baseline-approval-workspace.md). The UI drafts from the
latest published header/detail (which may be scheduled), publishes a whole
snapshot with the observed version, and reads the owned device/segment context
before displaying acknowledgement history. It does not add an idempotency
receipt to baseline publication or retry uncertain requests. Current contract
spelling, role/tenant/time/owner semantics and migration 0017 remain unchanged.

The original MG-090/MG-094 backend gaps are implemented incrementally: reviewed source registration, user/session lifecycle, mappings/archive, human incident lifecycle, baseline publication and selected audit reads exist. Closed workspace-settings APIs are added in checkpoint60, with actual acceptance recorded in state. Sensor, user and audit workspaces are locally verified under checkpoints56/57/59. Remaining Settings UI and complete native/release gates are tracked in the current state ledger. Preserve optimistic concurrency, reasoned mutations and no-store one-time-token responses. Audit verification is read-only. Ingestion retains ADR-0009 indexed transactional outcomes; generated OpenAPI is the current exact route contract.

Every endpoint declares role and tenant scope. IDs are opaque; user-supplied IDs never confer access. Lists are paginated/capped. Mutations validate state transitions and write audit in same transaction where feasible. Ingestion response reports accepted/duplicate/rejected counts without echoing secrets/raw sensitive request. Use request IDs and safe error codes.

## Selected metadata CSV preparation

`POST /api/v1/exports` accepts analyst/admin cookie sessions with current Origin/
CSRF authority. [ADR-0037](adr/ADR-0037-selected-metadata-csv.md) defines selected
`events` or `incidents`, 1-100 unique `(kind,id)` keys, strict closed input and no
query parameters. Incident kinds are network, sensor and manual; event selections
use event only. Foreign/missing records produce one generic 404 with no partial
output. One tenant-scoped SQL statement snapshots each selected resource.

The typed JSON receipt contains the exact selection, export UUID/server time,
column version, fixed CSV filename/media type, row/byte counts, UTF8 CSV and SHA256.
Every receipt and row states `synthetic_lab`. Bodies cap at 16 KiB before parsing,
CSV at 128 KiB without truncation; budgets are 10/user and 100/tenant per minute,
with a three-second SQL deadline. Quote-all/apostrophe-prefixed literal text,
UTF8 BOM and CRLF preserve cells and leading zeros. Editing/resaving external
spreadsheets can change interpretation; no universal formula safety is claimed.

A minimized `export.prepared` audit under `metadata_export` commits before content
returns. It stores counts/resource/column version and selection/content hashes,
never selected IDs or CSV content. Existing audit rows/replies/hash bytes remain
unchanged; export rows alone require the additive export metadata leaf. Preparation
is not proof of download, and explicit retries can create another audit record.
Browser selection/download acceptance remains separate work under FR-023/MG-082.

[The CSV workspace](96-selected-metadata-csv-ui.md) consumes this same preparation
contract without adding routes. Current-page selection is cleared on scope or
session changes. The client checks exact ordered references, resource/filename,
row/UTF8 bytes, reviewed column header and SHA256 before requesting a download.
Pending requests cancel on view close; duplicate activations do not prepare twice.
The existing audit workspace projects only minimized preparation facts and does
not treat preparation as delivery or independent integrity assurance.

## MFA and OIDC lab routes (F6; ADR-0052)

`POST /api/v1/auth/login` returns `SessionView` (unchanged) or, when a second step is needed, `MfaChallengeView` with no cookie. Pre-session routes check the configured Origin and rate limits: `POST /auth/mfa/verify`, `POST /auth/mfa/challenge/enrollment`, `POST /auth/mfa/challenge/enrollment/confirm`, `GET /auth/oidc/providers?tenant_slug=`, `POST /auth/oidc/start`; `GET /auth/oidc/callback` is a browser redirect authenticated by the single-use state and a binding cookie. Session routes (CSRF on writes): `GET /auth/mfa`, `POST /auth/mfa/enrollment`, `POST /auth/mfa/enrollment/confirm`, `POST /auth/mfa/remove` (password and code); administrator: `GET|PUT /auth/mfa/policy`, `GET|POST /oidc-providers`, `GET|PATCH|DELETE /oidc-providers/{provider_id}`, `GET|POST /oidc-providers/{provider_id}/identities`, `DELETE /oidc-providers/{provider_id}/identities/{external_identity_id}`. No response contains a TOTP secret after enrollment, a recovery code after its first display, a client secret, or a challenge token other than the one just issued.
