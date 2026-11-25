# 06 — Data Contracts

[Checkpoint216](216-audit-epoch-seal-dashboard.md) adds the exact preview execution capability and uses the existing seal and independent receipt contracts in Audit history.

[Checkpoint215](215-audit-epoch-seal.md) adds exact audit epoch plan and receipt contracts, schema 0044 and portable format 16 binding.

[Checkpoint214](214-audit-epoch-preview.md) adds a bounded administrator audit epoch preview with a locked head, canonical sequence and hash, the UTC age cutoff, and explicit linked-history counts. Invalid and incomplete results carry verification evidence without a proposed prefix.

[Checkpoint97](97-private-saved-filter-api.md) adds the private saved-filter contract under ADR-0038: closed typed resource predicates, current tenant/owner authority, bounded versioned CRUD and minimized transactional audit. Generated contracts now classify 76 total/67 browser operations. Final domain/foundation106 and native application200 pass; saved-filter UI acceptance remains next.

These are conceptual contracts to implement as Pydantic schemas, SQL constraints, OpenAPI schemas and frontend types. Keep field names/enums synchronized; do not expose ORM objects directly.

Workspace preferences under [ADR-0035](adr/ADR-0035-workspace-label-settings-and-boundaries.md)
are a closed display-label override, separate from provisioning identity and
runtime configuration. Minimal tenant context excludes approval metadata. Admin
settings distinguish inherited version0/null actor/time from configured versions
1..2147483647 with real update provenance. Expected-version writes serialize
first creation, preserve no-ops and commit minimized audit with the override.
Read-only boundary facts expose no secret, feature switch or enablement authority.
Migration0018 adds only the tenant-owned override and composite updater FK.

[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md) is authoritative for replay identity, timestamp precision, indexed batch outcomes, checkpoints, immutable historical references and durable evaluation. Executable schemas add `source_session_id`, `fingerprint_version`, `stable_record_key`, `capture_segment_id`, `mapping_revision_id`, `baseline_revision_id` and evaluation time quality where applicable. Referenced tenant resources require composite tenant foreign keys. Zeek UID alone is not stable replay identity.

The first executable network contract is in `packages/contracts/src/mediguard_contracts/network.py`, with synthetic fixtures and validation tests. [Foundation record](32-contracts-and-database-foundation.md) defines current limits and verification scope. Unrepresentable/malformed source times are rejected rather than normalized into an event with an invented time; `invalid_source_time` is a row rejection, while stored valid events carry `normal` or `skew_suspected`.

## Canonical network event

Current source registration is implemented under [ADR-0019](adr/ADR-0019-reviewed-fixture-source-sessions.md) and [evidence](40-reviewed-source-sessions.md). Machine credentials derive tenant/sensor/segment; the server catalog pins reviewed hand-authored bytes, canonical manifest and synthetic interval. Default identity is unique per tenant/sensor/fixture with a null simulation UUID; intentional runs persist an explicit UUID. Changed pins conflict; retry/rotation preserves the source and creation-credential lineage. The three machine operations are excluded from browser eligibility. Registration does not imply event ACK, completion/watermark, Zeek runtime or outbox implementation.

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | Server-generated canonical ID |
| `tenant_id` | UUID | Derived from authenticated sensor context |
| `source_id` | UUID/string | Server-derived sensor ID |
| `source_type` | enum | `zeek` or `fixture` |
| `source_event_id` | string | Zeek UID or fixture event key |
| `event_fingerprint` | string | Stable dedupe hash |
| `observed_at` | UTC timestamp | Source `ts`, preserved |
| `received_at` | UTC timestamp | Server time |
| `time_quality` | enum | `normal`, `skew_suspected`, `invalid_source_time` |
| `origin_ip` / `origin_port` | IP / integer | Zeek `id.orig_h` / `id.orig_p` |
| `responder_ip` / `responder_port` | IP / integer | Zeek `id.resp_h` / `id.resp_p` |
| `transport` | string/enum | TCP/UDP/ICMP/other as emitted |
| `service` | nullable string | Zeek service if present; never infer |
| `connection_state` | nullable string | Zeek `conn_state` |
| `duration_ms` | nullable number | Non-negative when present |
| `origin_bytes` / `response_bytes` | nullable integer | Metadata only |
| `origin_packets` / `response_packets` | nullable integer | Metadata only |
| `device_id` | nullable UUID | Resolved by server-side mapping |
| `identity_method` | enum | `static_ip`, `dhcp_lease`, `arp_observation`, `unresolved` |
| `identity_confidence` | enum | `high`, `medium`, `low`, `unknown` |
| `sensor_interface` | nullable string | Trusted from sensor configuration, not arbitrary event body |
| `fixture_id` | nullable string | Synthetic replay traceability |

Never include raw payload, packet bytes, full PCAP, patient/clinical values or arbitrary unbounded JSON blobs.

## Zeek mapping

- `ts` → `observed_at`; `uid` → `source_event_id`.
- `id.orig_h` / `id.orig_p` → origin endpoint.
- `id.resp_h` / `id.resp_p` → responder endpoint.
- `proto` → transport; `service` → service if emitted; `conn_state` → connection state.
- `duration`, `orig_bytes`, `resp_bytes`, `orig_pkts`, `resp_pkts` → metadata fields.
- `missed_bytes` may be surfaced as a source visibility metric if supported by pinned version; it is not proof of total capture loss.

Zeek fields vary by version/protocol. Required fields must validate; optional fields remain nullable. Keep fixtures generated by the exact Zeek release used by CI.

## Identity contract

MVP resolves origin IP to a static configured mapping inside a tenant/lab segment. Mapping includes effective period and optionally MAC/interface context. IP is not a stable hardware identity. If zero or multiple devices match, leave unresolved/ambiguous; do not guess.

Executable inventory/mapping schemas are in `apps/api/src/mediguard_api/inventory/schemas.py`; [ADR-0013](adr/ADR-0013-inventory-and-historical-static-identity.md) and [checkpoint](34-inventory-and-static-identity.md) specify fields, bounds and tests. Stable mapping bindings reference tenant/device/capture segment; append-only revisions reference author, address, confidence, state, rationale and UTC effective/recorded times. Choose the highest published version eligible at source time before filtering address/state/end. This supports future cancellation and prevents old revisions from reappearing. Archive time affects current/future identity while preserving earlier resolution. The internal resolver returns resolved/unknown/ambiguous, exact selected revision or bounded candidate IDs/count lower bound. [Ingestion](42-durable-metadata-ingestion.md) now persists that selection and normalized candidate rows. Device profile/name edits do not rewrite mapping snapshots or stored evidence.

## Sensor credential contract

One high-entropy token per sensor. Store only a one-way hash/HMAC using a server-held pepper. Display raw token once. Bind token to sensor and tenant server-side. Revoke/rotate with audit event. Use TLS outside local development. The request body cannot select a different sensor or tenant.

Executable registry/credential/heartbeat contracts are in `apps/api/src/mediguard_api/sensors/`; [ADR-0014](adr/ADR-0014-sensor-credentials-and-heartbeat-contact.md) and [checkpoint](35-sensor-credentials-and-heartbeat.md) define current evidence. Sensor bearer proofs are separate from user sessions; only token HMAC/key fingerprint are stored, with one unrevoked credential per sensor. Heartbeat UUID keys are scoped by credential-derived tenant/sensor; same normalized request returns its original ACK without refreshing last-seen, conflicts return 409. Receipts preserve credential/sequence/server contact/previous-contact lineage and typed reported diagnostics. Sender clocks and body identity/payload extensions are rejected. Contact time is sampled after authenticated serialization and is not wire-arrival measurement; diagnostics/declared mode never establish packet coverage.

[Checkpoint134](134-revoked-sensor-proof-retention.md) defines the additive revoked proof policy, bounded erasure receipt and preserved credential identity on the isolated branch.

## Executable baseline contract

`apps/api/src/mediguard_api/baselines/` implements tenant/device/capture-segment containers and immutable full approval snapshots under [ADR-0016](adr/ADR-0016-immutable-scoped-baseline-publication.md); [evidence](37-baseline-publication.md) records exact scope. Revisions contain state/version, owner/approver, rationale, UTC recorded/effective interval and derived peer/service counts. Required explicit arrays are bounded to 100 each; canonical peer IPs and scoped nullable service tuples are unique. Peer annotations do not infer identity; configured service labels do not imply observed L7 telemetry. PostgreSQL composite tenant and same-revision peer FKs use RESTRICT. Normal publication cannot backdate.

Historical selection uses highest eligible publication version before state/end filtering. Active empty policy is distinct from missing/not-yet-effective/retired/expired configuration. Current context includes published version, explicit status/reason and selected full snapshot when available. Device archive excludes at/after archive time; earlier policy remains readable. Ingestion now persists the selected immutable baseline/revision and reason at original source time. Detection evaluation and alert evidence remain required; pending jobs do not claim implemented detectors.

## Executable batch ingestion

[ADR-0021](adr/ADR-0021-durable-reviewed-metadata-batches.md) and
[checkpoint 42](42-durable-metadata-ingestion.md) define the bearer-only
`POST /api/v1/ingest/zeek/connections` contract. A version-one envelope carries
`source_session_id`, `batch_id` and 1–500 `records`, each with `stable_record_key`
and `zeek_json`. JSON text preserves exact inner numbers; rows are capped at
16 KiB and the body at 1 MiB. Reviewed packaged facts must match the source pins.
Numeric coefficient/exponent encodings are bounded to 100; scaling is exact.

Receipts include the original receive time, input/accepted/duplicate/rejected
counts and ordered `{index, outcome, code, event_id}` results. Envelope errors
are atomic; valid envelopes permit safe indexed rejections. Semantic batch hashes
exclude UID changes, bind order and prevent conflicting key reuse. Events,
historical snapshots/candidates, results, pending jobs and audit commit together.
Retries preserve prior attribution/contact. No raw malformed JSON is persisted.
Finite reviewed fixture completion now has an immutable sensor-only receipt under
[ADR-0022](adr/ADR-0022-fixture-completion-and-final-watermark.md) and
[checkpoint 43](43-source-completion-watermarks.md). POST
`/api/v1/sensor/source-sessions/{source_id}/complete` accepts only schema version
and completion UUID; GET `/completion` recovers the same receipt. Server-derived
count/interval/facts digest/final watermark and completing credential are bound to
the registered source. Incomplete inputs cannot complete; closed sources accept
only existing event duplicates, matching prior receipts or safe rejections. A new
distinct key receives `source_completed`. Event clock basis is explicitly
`registered_fixture`, preserving original wall-clock skew. Event/completion jobs
remain pending; full source lifecycle, worker evaluation, forwarder and event
read/UI remain required.

## Alert contract

Fields: `id`, `tenant_id`, `rule_id`, `rule_version`, `title`, `description`, `severity`, `confidence`, `status`, `first_seen_at`, `last_seen_at`, `event_ids[]`, optional `device_id`, `identity_method`, `identity_confidence`, `evidence_facts[]`, `created_at`.

- Severity: `info`, `low`, `medium`, `high`, `critical`. Demo rules should generally top out at `high`; critical requires separate rationale/review.
- Confidence: `low`, `medium`, `high`, `unknown`, with textual basis; not a numeric probability.
- Every factual evidence item references an event or server-side configuration record.

## Incident contract

`id`, `tenant_id`, `title`, `summary`, `status`, `severity_max`, `alert_ids[]`, `device_ids[]`, `opened_at`, `updated_at`, optional `resolved_at` and `assigned_to`.

Statuses: `open`, `under_review`, `resolved`. Notes are separate immutable records with author, timestamp and bounded content. Status changes are audited. Reopen must preserve history.

## Audit event contract

The selected admin HTTP projection and read-only verification are defined in
[checkpoint 58](58-audit-read-and-verification-api.md) / ADR-0034. Sequences and
heads are exact decimal strings; minimized metadata fields are explicitly
required. Signed pages descend by tenant sequence. Verification variants
distinguish verified, invalid and incomplete at the observed locked head; a
limit cannot become success or a tampering claim. Missing head preserves
unavailable authentication. Existing canonical encoding and append transactions
are unchanged; consistent privileged rewrites require independent anchoring.

`id`, `tenant_id`, `sequence`, `actor_type`, optional `actor_id`, `action`, `resource_type`, `resource_id`, `occurred_at`, `request_id`, redacted metadata, `previous_hash`, `entry_hash`.

Canonicalize hash input (stable JSON order, UTF-8 and documented timestamp serialization). A chain is tamper-evident for application-level modification, not tamper-proof against a privileged database rewrite. External/WORM anchoring is later work.

## API envelope and lifecycle

Use a consistent error envelope with machine code, human-safe message and request ID. No stack traces/raw DB errors. Lists are paginated and capped. Use ISO-8601 UTC. Retention is configurable and entity-specific; do not hardcode a universal legal duration.

## Executable browser/user contracts

`apps/api/src/mediguard_api/auth/schemas.py` defines strict extra-field rejection, secret-wrapped bounded password inputs, safe user views and UUID cursor pages. The error contract is `{"request_id": "UUID", "error": {"code": "stable_code", "message": "safe text"}}`; validation errors never include submitted values. Login/me/rotation return user, CSRF proof and absolute expiry; the session credential appears only in a host-only HttpOnly cookie. User views omit password/session hashes. User access PATCH requires a positive integer version and non-null role/active changes; conflicts return 409.

Migration `0003_browser_auth` adds tenant-owned sessions with a composite tenant/user FK, stored token HMAC, user-version snapshot, created/authenticated/expiry/revocation times and indexes. `auth_rate_buckets` is explicitly global infrastructure state containing HMAC-only keys and short-lived counters, never plaintext credential-routing labels. [ADR-0012](adr/ADR-0012-browser-authentication-and-session-lifecycle.md) and [verification](33-authentication-and-access.md) define its narrow exception to tenant-owned query rules. Future resource and sensor contracts still require implementation and their own authorization tests.

## Generated browser contract

[ADR-0017](adr/ADR-0017-generated-browser-contract-and-transport.md) and [client evidence](38-browser-contract-and-client.md) freeze the current complete OpenAPI schema in `packages/contracts/openapi.json` and generate TypeScript inputs/results plus standalone runtime validators. Browser eligibility comes from actual cookie dependencies plus the explicit login exception; health and sensor bearer calls remain excluded. `pnpm api:generate` updates reviewed artifacts; read-only `pnpm api:check` gates CI/production prebuild. No runtime secrets, dotenv, DB or external schema source is used by export.

The browser transport validates/encodes same-origin requests, bounds decoded JSON responses, rejects unsafe integers/unreviewed fields, keeps source timestamp strings intact and maintains CSRF only in private session memory. Raw error bodies are never surfaced. Aborted/timed-out/lost mutation responses can have `unknown` outcome and require refresh/reconciliation, not automatic replay. Server business validation, current role and tenant authorization remain authoritative. Real UI session/query invalidation remains the next acceptance gate.


## Internal sensor visibility evidence

[ADR-0026](adr/ADR-0026-durable-sensor-visibility-episodes.md) and
[checkpoint 47](47-durable-sensor-visibility.md) add versioned SYS-001 receipt jobs,
sensor timers/high-water clocks and unique tenant/sensor/basis-sequence episodes.
Enrollment and exact heartbeat ID/sequence/server-time composite FKs bind evidence;
basis, detection and optional exact-next-receipt recovery clocks stay separate.
Each episode owns a low-severity, high-evidence, unknown-device-identity alert and
sensor incident with independent human disposition. Network device/responder
keys are not fabricated for a sensor gap. These are internal database contracts;
existing machine DTOs and frozen browser OpenAPI remain unchanged. MG-053/054/094
must expose authorized typed network/sensor resource kinds and immutable workflow
history before dashboard/analyst use. Future timers are scheduled work; finite
worker reporting includes due/outstanding/failed work separately.


## Authorized normalized event views

[ADR-0027](adr/ADR-0027-authorized-evidence-reads.md) and
[checkpoint 48](48-normalized-event-read-api.md) define analyst/admin-only event
summary/detail and a maximum-100-row page. Counter and exact decimal fields are
bounded strings; observed/received/snapshot times are distinct. Selected identity,
mapping, baseline and bounded candidate references retain their original meaning.
No accepted credential reference or original raw input is exposed. Closed filters
use timezone-aware timestamps with at most six fractional digits and half-open
bounds. HMAC cursor positions bind tenant/user/purpose/filters but grant no
permission. GETs recheck current session/role and use hash-only rate budgets and
transaction-local SQL deadlines. Viewer alert summaries must not reuse the raw
metadata DTO. Human/manual workflow contracts remain required before full UI.

## Typed investigation views

[ADR-0028](adr/ADR-0028-typed-investigation-evidence.md) and
[checkpoint 50](50-typed-investigation-read-api.md) define separate tagged network
and sensor alert/incident responses. Details/nested queries require kind, and
unified cursors include kind so equal UUIDs/timestamps remain distinct. Viewer
evidence is a selected-fact projection, excluding full event detail, counters/
history, credential/hash/lease fields and original input. Rule/version/digest,
original identity/policy/source refs and distinct clocks are preserved. NET-003
positive snapshots retain original counts and five stored witnesses; SYS-001
exposes exact server receipt/recovery facts and decimal-string sequences. Human
disposition remains independent. Closed bounded pages and safe missing-evidence
responses do not replace full manual workflow/history and UI acceptance.

## Human investigation records

[ADR-0029](adr/ADR-0029-human-investigation-workflow.md) and
[checkpoint 51](51-human-investigation-workflow.md) add six tables: manual
incidents, typed FK-backed handles, immutable operation receipts, history, notes
and explicit manual alert links. `(tenant_id,kind,id)` distinguishes equal UUIDs
across network/sensor/manual parents, with exactly one real matching parent FK.
Receipt/history/note/link composite references bind the exact owned parent,
actor, operation, action and human version; history also binds its exact audit
entry. New automatic parents register transactionally. Migration 0016 backfills
labelled initial state only; earlier human actions remain unknown. Nonempty
workflow downgrade is refused.

Human writes advance a strict expected version and atomically persist all
effects. Operation UUID plus a domain-separated keyed canonical-intent digest
supports original acknowledgements after response loss; changed intent conflicts.
`recorded_at` is server record time, not a physical commit clock or current-state
claim. Human history/notes paginate by immutable version. History continuity,
current state and child counts are checked; corruption is unavailable, never
silently repaired. Manual cases begin empty with unknown severity and use human
record time; maximum severity derives only from explicitly attached rule alerts.
Automatic membership and detection/contact clocks retain their original meaning.
Application immutability does not prevent a privileged full database rewrite.

[Checkpoint99](99-safe-note-format-api.md) and
[ADR-0039](adr/ADR-0039-safe-formatted-investigation-notes.md) add an immutable
body_format marker to investigation notes through migration0020. Requests may
omit it for the original plain_text behavior; reads require the persisted known
value. Existing notes are explicitly plain and keep their original text/history/
receipt/audit data. Plain canonical operation digests remain byte-compatible;
Markdown includes its format and cannot reuse an operation with another
interpretation. Downgrade refuses Markdown data rather than silently dropping
its meaning. All existing parent/tenant/actor/version and Unicode/body bounds
remain. No packet content, provider egress or new inference is introduced.

## Selected monitoring reads

[ADR-0030](adr/ADR-0030-monitoring-summary-and-observed-reads.md) and
[checkpoint 52](52-monitoring-read-dependencies.md) add selected retained-record
counts, original attributed peer groups and reverse real alert/case membership.
Counts are canonical int64 decimal strings, never browser numbers. Null times
mean unrecorded; coverage is explicitly unverified. Sensor contact follows the
same receipt/enrollment/current-credential clock guards as registry views.
Inventory/archive, rule severity, human disposition and original identity/time
remain separate. Query failure is unavailable rather than an empty summary.

Observed groups use the original device/segment/responder IP/port/transport,
confidence/skew counts and separate original source/receive ranges; no raw
counters/history/input or credential fields. Peer cursors contain actual endpoint
keys and bind tenant/actor/parent/filter/purpose. Reverse cases require actual
automatic or explicit manual FK links; kind disambiguates equal UUID namespaces.
Optional event origin/responder port filters include zero and preserve exact
previous event cursor contexts when absent. All-role approved summaries do not
grant viewer access to full normalized metadata. Pages are bounded live reads,
not a repeatable snapshot or proof of measured coverage/capacity.

## Selected CSV contract

[ADR-0037](adr/ADR-0037-selected-metadata-csv.md) adds a closed selected events/
incidents request and ephemeral typed CSV receipt; exact fields, caps, columns
and audit behavior are documented in [checkpoint95](95-selected-metadata-csv-api.md).
Resource/kind disambiguates incident UUID namespaces, explicit selection order is
preserved, and all rows carry synthetic_lab provenance. Export audit facts add
only resource/count/column version and selection/content hashes. Existing audit
storage, wire replies and hash encoding remain unchanged for historical records.
No database migration, durable export object or additional collection is added.

## Synthetic DNS enrichment contracts (ADR-0047)

`ZeekDnsQuery` (`mediguard_contracts/dns.py`) is a closed allowlist (`extra="forbid"`) of
`ts`, `uid`, `id.orig_h`, `id.resp_h`, `id.resp_p`, `proto` (`tcp`/`udp`), `query`,
`qtype_name` (`A`, `AAAA`, `CNAME`, `PTR`, `SRV`), optional `rcode_name` and up to eight IP
`answers`. `query` is normalized (lower case, one trailing dot removed, IDNA, at most 253
characters, LDH labels of at most 63) and must end in `.test`, `.example` or `.invalid`
(`in-addr.arpa`/`ip6.arpa` for PTR only). `dns_fingerprint_version = 1` binds tenant,
sensor, stable record key, time, endpoints, protocol and name. The conn `CanonicalEvent`
id and fingerprint are separate and pinned by a regression test.

HTTP: `POST /api/v1/ingest/zeek/dns` (sensor bearer; body `schema_version`, `batch_id`,
`records[{stable_record_key, zeek_json}]`, at most 500 rows of 16 KiB; no `sensor_id` or
`tenant_id`; 409 `dns_enrichment_disabled` / `dns_sensor_not_enabled` when off; per-row
codes `invalid_dns_query`, `record_conflict`, ...). Analyst and administrator reads:
`GET /api/v1/events/dns`, `/events/dns/{id}`, and `EventDetail.observed_names` (at most 10,
read-time). DNS-001 alerts are not served from private endpoints any more; see the signal
alert contracts below. Administrator only:
`GET`/`PATCH /api/v1/dns/settings` (workspace switch, version checked) and
`PATCH /api/v1/dns/sensors/{id}` (per-sensor opt-in). Baseline publication accepts optional
`approved_domains` (normalized reserved suffixes, at most 100; omitted means carried
forward) and snapshots return `approved_domains[{id, suffix}]`. The retention policy gains
`dns_observation_days`.

## Unified signal alert contracts (ADR-0060)

Every non-NET, non-SYS rule writes `signal_alerts`, typed `signal_alert_evidence`,
`signal_incidents` and `signal_incident_alerts`. The existing unified reads gain `kind=signal`
(alerts and incidents) and the rule filter gains `DNS-001`. `SignalAlertView` keeps
`severity` (`low`/`medium`), `evidence_confidence` (`high`/`medium`) and `identity_confidence`
(`high`/`medium`/`low`/`unknown`) as separate fields, declares `time_basis=source_event_time`
and names its subject (`device`, or `segment_address` for later rules). `SignalIncidentView`
shares the human disposition fields with the other incident kinds. Evidence items are a
discriminated union on `kind`: `network`, `sensor` and `dns_observation` (`DnsEvidence`).
`DnsEvidence` carries `names_withheld`; for viewers `query`, `answers` and `approved_domains`
are null and no name appears. Names for analysts and administrators are untrusted text and are
rendered as text. The evidence bundle and assistance draft carry `SignalAlertFact` with
`evidence_names_excluded=true` and no name or address. The CSV export, saved filters (schema
version 1), manual attachment (`alert_kind=signal`), notes, history, assignment, status,
retention hold and retirement accept the `signal` kind. Dashboard totals gain a `signal`
count. `GET /api/v1/dns/alerts` and `/dns/alerts/{id}` are removed.

## Synthetic passive identity contracts (ADR-0048)

`PassiveIdentityObservation` (`mediguard_contracts/identity.py`) is a closed allowlist
(`extra="forbid"`): `ts`, `uid`, `kind` (`dhcp_lease` or `arp_observation`), `mac`
(normalized lower-case colon form, **only the synthetic locally administered `02:` prefix**),
`ip`, `lease_seconds` (60 to 604800, DHCP only) and an optional `segment` slug that must equal
the sensor's own segment. Hostname, client id, vendor class, FQDN, options and any payload are
rejected. `identity_fingerprint_version = 1` binds tenant, sensor, stable record key, time,
kind, MAC and address.

HTTP: `POST /api/v1/ingest/zeek/identity` (sensor bearer, same batch shape as DNS; 409
`identity_enrichment_disabled` / `identity_sensor_not_enabled` when off; per-row codes
`invalid_identity_observation`, `segment_mismatch`, `record_conflict`, ...). Analyst and
administrator reads: `GET /api/v1/identity-observations`, `/identity-observations/{id}` (with
the stored ID-001/ID-002 evaluations) and `/identity/resolution` (precedence outcome at an
instant). Administrator only: `GET`/`PATCH /api/v1/identity/settings`,
`PATCH /api/v1/identity/sensors/{id}`, `POST /api/v1/device-bindings` and
`POST /api/v1/device-bindings/{id}/revisions` (append-only, version checked, never backdated).
Analysts also read `GET /api/v1/device-bindings`, `/device-bindings/{id}` and `/revisions`.
Viewers receive 403 on all of these. The retention policy gains `passive_identity_days`.

### Synthetic external imports (F11, ADR-0057; local lab only, external gate open)

Versioned (`contract_version` 1) closed CSV or JSON files, uploaded by an administrator as
`POST /api/v1/imports {kind, format, content}` (dry run, stores a `previewed` batch and its diff),
then `POST /api/v1/imports/{id}/apply`. Kinds: `cmms_assets` (`asset_tag`, `model`,
`location_label`), `nac_endpoints` (`mac` with the synthetic `02:` prefix, `ip`, `segment` slug,
`posture`) and `lldp_neighbors` (`asset_tag`, `neighbor_chassis`, `neighbor_port`). Unknown or
person-like columns refuse the file; limits are 200,000 characters, 500 rows and 64 characters per
cell. The digest is per tenant, so a repeat upload or apply is idempotent. Reads: `GET /imports`,
`/imports/{id}`, `/imports/{id}/export` (CSV with every cell apostrophe-prefixed), all administrator
only; `GET /devices/{id}/external-attributes` and `GET /binding-suggestions` for analysts and
administrators; `POST /binding-suggestions/{id}/approve|reject` administrator only. Viewers receive
403. The retention policy gains `external_import_days` (stored and audited; no expiry yet).

Signal alerts add family `identity`, rules `ID-001` (device subject) and `ID-002`
(`segment_address` subject) and the evidence kind `identity_evaluation` (`IdentityEvidence`):
`macs_withheld` is true for viewers and then no hardware address appears in the evidence;
witnesses (`IdentityWitness`) freeze the claiming observations at evaluation time. The
evidence bundle, CSV and assistance projection never carry a hardware address.

## Persisted source expiry

[Checkpoint117](117-source-expiry-machine-guards.md) and
[ADR-0045](adr/ADR-0045-source-retention-state.md) bound receipt lifetime: a
persisted tenant/source run returns fixed HTTP410 source_expired from the five
source-bound machine operations after current authentication and ownership.
Run state or a regressed clock cannot reactivate it. Before expiry, original
ACKs remain valid. Forwarder stops and preserves pending/checkpoint bytes without
quarantine or automatic re-registration. Explicit new simulation IDs remain
separate sources. This isolated guard adds no cleanup producer, public policy
switch or developer expiry; all read/worker consumers remain required.
