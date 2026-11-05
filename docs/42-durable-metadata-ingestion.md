# 42 — Durable reviewed metadata ingestion

## Scope and decision

CP6 / Sprint 3, partial MG-011/033/034/035/061/090/091/092, under
[ADR-0021](adr/ADR-0021-durable-reviewed-metadata-batches.md),
[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md),
[ADR-0013](adr/ADR-0013-inventory-and-historical-static-identity.md) and
[ADR-0016](adr/ADR-0016-immutable-scoped-baseline-publication.md).
Full [roadmap](28-implementation-roadmap.md) commitments remain required.

The sensor-only `POST /api/v1/ingest/zeek/connections` now accepts a registered
reviewed fixture source, batch UUID and bounded indexed metadata rows. It is
separate from cookie authority, source registration and heartbeat rate budgets.
Credential-derived tenant/sensor/segment and source pins govern acceptance; body
identity extensions, foreign sources and arbitrary unreviewed metadata are denied.

Each row contains a stable key and a JSON metadata string. This preserves exact
decimal numbers through framework envelope decoding. Existing closed JSON parsing
rejects unknown fields, duplicate keys, malformed/nonfinite values and oversized
lines; the envelope is capped before JSON parsing. Valid envelopes permit indexed
row rejection. The largest accepted envelope has at most 500 rows, each at most
16 KiB, within a 1 MiB body. Invalid Unicode/envelope structure rejects atomically.

A version-one complete-facts digest includes every validated observation except
the unstable Zeek UID. It normalizes IP/decimal representation, distinguishes
missing counters from zero, and detects conflicting metadata beyond the smaller
event fingerprint. Decimal encodings are bounded to 100 coefficient digits and
exponent magnitude 100. Timestamp precision and duration-to-millisecond scaling
no longer rely on ambient Decimal rounding.

Immutable batch receipts bind ordered semantic row hashes. Matching retries return
the original outcomes, event IDs and receive time, including after response loss,
credential rotation or catalog withdrawal. Changed batch content conflicts; new
batch UUIDs with the same event return duplicate IDs. Existing stable keys with
different facts are rejected. A new record needs the packaged reviewed input and
matching source pins; unavailable input yields 503 and no durable ACK. Malformed
text is never stored or echoed: its hash contributes to the batch digest, while
the receipt retains only index, outcome, fixed code and authorized event ID.

## Persistence and historical attribution

Additive migration `0009_metadata_ingestion` introduces typed `network_events`,
`event_identity_candidates`, `ingest_batches`, `ingest_results` and
`evaluation_jobs`. Existing source/mapping/baseline parents receive additional
composite unique keys before dependent FKs are installed. All deletes restrict;
the migration does not rewrite previous revisions or seed data.

One transaction commits accepted events, indexed outcomes, historical mapping and
baseline references, candidate ambiguity, one pending job per event and audit
append. Function-scoped sensor authorization commits before successful HTTP.
Tenant/credential/sensor locking provides a serial order against revocation,
concurrent retries and configuration changes. Receipt retries do not refresh
heartbeat contact or re-resolve stored attribution.

Attribution selects configuration at the original source timestamp. Resolved
static identity retains the device/mapping/revision and confidence. Unknown or
ambiguous identity retains no guessed device; candidates have bounded normalized
rows and same-segment/parent FKs. Baseline selection retains the exact selected
revision and active/missing/scheduled/expired/retired reason; an inactive snapshot
is not treated as an active baseline. Original source and server receive/snapshot
times remain distinct, with wall-clock skew recorded. Historical fixture clock
eligibility and completion watermarks still require their own increment.

Composite FKs prevent same-tenant foreign sensor, source, device, segment,
credential and configuration-parent substitutions. Results/jobs cannot reference
events from another source. There is no arbitrary metadata JSON storage column.

## Inspection and implementation

Read AGENTS/project implementation, ingestion and database/auth skills; state,
roadmap/backlog, contracts, sensor specification and applicable ADRs. Inspected
current source registration, credential dependency/locks, HTTP bounds, historical
resolver, baseline selector, audit primitives, factory/schema classification,
models/migrations, package manifests, PostgreSQL fixtures, browser wire/type
checks and running local services before implementation.

Implemented contracts and reviewed keyed input lookup first, then parent bindings,
typed storage/migration, thin sensor route/service and atomic receipts/jobs/audit.
Added focused exact-number and real PostgreSQL tests, refreshed the complete
OpenAPI/generated static types, and excluded ingestion from browser authority.
Browser operation metadata and validators retain the same 33 eligible operations.

The first migration trial exposed index/parent operation ordering; corrected before
acceptance. Tests also corrected their retired-policy setup to publish an initial
active revision at a valid injected clock before retiring it. A malformed surrogate
is an envelope rejection by Pydantic, not an indexed row outcome. The commit-fault
test marks the ingestion transaction so it fails after its writes, rather than
only failing the separate infrastructure-budget transaction.

## Verification

Focused PostgreSQL run: **66 passed in 116.99s**, before additional batch-limit,
rotation/budget/race, foreign-parent and source-upgrade cases were added. The full
suite includes those additional cases: **507 passed in 588.52s**, including
**301 real PostgreSQL cases** and 206 non-PostgreSQL tests; none skipped.
Collection by PostgreSQL marker independently confirmed the 301/507 split.
The full gate covers empty/prior migration upgrades, model drift, safe envelopes
and indexed errors, largest batch, exact decimals, semantic UID-independent retry,
changed batch/record conflict, intentional runs, catalog withdrawal, committed
response loss, post-write commit/audit failure, source ownership, rotation,
revocation/concurrency, independent budgets, historical active/inactive policy,
unknown/ambiguous attribution and database owner/parent/deletion constraints.

Client/session **48 tests** and negative type cases pass, including machine-only
ingestion exclusion. Ruff check/format and strict mypy (**71 sources**) pass.
Web ESLint/TypeScript/Prettier, schema/client drift and production build pass.
Locked/hash-required Python dependency audit and JavaScript moderate-level audit
report no known vulnerabilities. This does not override the separate failed Zeek
image scan.

Real application desktop/mobile browser regression: **12 passed in 39.5s**, with
owned services/schema/private files cleaned. Contracts and API sdist/wheels build;
an import proof loads both packages from their wheels, resolves the packaged
reviewed record and verifies 40 operations/33 browser operations. No separate
prototype browser or Zeek replay rerun is claimed for this backend increment.
Final Ruff formatting covers **121 files**; no lint/type/schema/whitespace failure
remains. Remote CI and fresh-machine acceptance remain unverified.

Dev was explicitly upgraded from `0008_source_sessions` to `0009_metadata_ingestion`
after stopping only the verified owned API process chain. Prior seeded tenant row
counts and private credential bundle remained identical; Alembic reports no model
drift. API restarted hidden as launcher **25404**. Live OpenAPI equals the frozen
40-operation contract; anonymous valid ingestion is 401 and authenticated replies
are no-store. Live reviewed input creates one durable event and one pending job;
fresh UID retry recovers the identical original receipt and a new batch returns
the same event as duplicate. SQL confirms high static identity, active historical
baseline, separate source/receive time and valid audit chain. All **13 doctor and
service checks pass**. No secrets were printed or reset. Final source/link/Git
evidence: **299 text files scanned with zero findings**, **305 inventory entries**,
**56 distinct local Markdown targets exist**, and whitespace check passed. Earlier
migrations remain byte-for-byte unchanged.

## Remaining work and limits

Pending jobs are not claimed evaluated or acknowledged by a detector. No alert,
incident, event browser read/UI, source completion/watermark, forwarder, capacity,
retention/recovery or full scenario acceptance is implemented by this increment.
The one approved hand-authored fixture does not prove a 1,000-distinct-event or
throughput target; 500 repeated records test batch bounds and deduplication only.
More reviewed scenarios and the complete native Zeek source path remain required.

No capture, packet payload, device control, external AI, push or deployment occurs.
The payload-probe authorization and image-hardening gates in
[checkpoint 41](41-zeek-header-verification.md) remain unchanged. SQL administrator
rewrite, trusted clocks, deployed TLS/proxy controls, retention and independent
review remain open risks. Next: MG-090 completion/watermarks; MG-091 durable
lease/retry/evaluation; MG-032/036 forwarder recovery; MG-092 rules consuming stored
snapshots; remaining MG-031 scenarios and analyst workflow. The goal remains active.
