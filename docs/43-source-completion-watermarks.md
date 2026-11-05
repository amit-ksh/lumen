# 43 — Reviewed fixture completion and final watermarks

## Scope and decision

CP6 / Sprint 3, reviewed fixture portion of MG-090 and prerequisites for
MG-032/036/043/091/092, under
[ADR-0022](adr/ADR-0022-fixture-completion-and-final-watermark.md) and
[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md).
The full [feature ledger](28-implementation-roadmap.md) remains required.

Implemented machine-only completion POST and receipt GET under the authenticated
source path. Request fields are only exact schema version and a stable completion
UUID. The server derives accepted distinct count, deterministic complete-facts
digest, original interval, final synthetic watermark, current completing
credential and completion time. Cookie sessions and body-supplied identity,
count/status/watermark claims confer no authority.

Incomplete sources cannot complete. Completion verifies all declared distinct
events and original time extrema, then stamps an inclusive final watermark at the
registered synthetic end. No further distinct records are admitted. Existing
batch receipts and event duplicates remain recoverable, while conflicting facts
retain their original rejection. A different completion key conflicts. Matching
retry preserves the original receipt, time and completing credential, including
after rotation or catalog withdrawal; revoked credentials cannot read it.

Completion is not contact, coverage, a rule result or incident disposition.
Fixture event clock basis is explicitly `registered_fixture`, preserving original
wall-clock skew and source/receive/snapshot timestamps. This allows the later
worker to distinguish registered synthetic time from live clock uncertainty.
Source completion does not claim live lateness/window implementation.

## Persistence and integrity

Additive `0010_source_completion` adds immutable `source_completions`. Composite
FKs bind tenant/source/sensor/current completing credential and the exact declared
record count/start/end from the source manifest. SQL prevents same-tenant foreign
credentials, mismatched counts/intervals and foreign completion-job sources.

Pending jobs gain explicit `event_ingested`/`source_completed` kinds and exclusive
event/completion references. Existing event jobs and fixture clock basis are
derived in the migration without rewriting event facts, source/receive times,
attribution, hashes, job IDs/state or audit. Receipt, completion job and audit
append share one transaction and commit before successful HTTP. Sensor owner locks
serialize ingestion/completion/revocation and conflicting concurrent completions.

The facts digest uses versioned JSON with immutable manifest/content pins and
stable key/complete-record-hash pairs in Python ASCII order, avoiding database
collation dependence. It excludes unstable UIDs through the existing record hash.
Server clock regression before source/credential creation or latest accepted event
receipt blocks new completion. Matching existing receipts remain recoverable.

Empty-completion downgrade is tested. Once completion evidence or a closed-source
outcome exists, downgrade fails before removing it. This does not remove the need
for reviewed backups/migration operations or protect against privileged SQL rewrite.
Earlier migration files remain unchanged.

## Inspection, changes and verification

Read AGENTS.md, implementation/ingestion skills, state/roadmap/backlog, source,
ingestion and clock ADRs. Inspected current manifests, auth/transaction boundary,
source/event/outbox models and services, source HTTP bounds, migration setup,
OpenAPI/browser eligibility, PostgreSQL fixtures/tests and actual local services.
Planned contract and immutable receipt before implementation, then migration,
completion service/thin routes, ingestion closure, generated contracts and tests.

Changed source and job/event models, additive migration, completion contracts and
service/routes, safe audit action/resource type, ingestion closure, schema/head
inventory checks, generated OpenAPI/static types and negative browser type cases.
The browser still has exactly 33 eligible operations; complete OpenAPI has 42.

Initial migration tests exposed naming-convention reapplication when dropping an
already named check constraint. Corrected all such drops with Alembic `op.f`;
no shared database was upgraded during those failing isolated tests.

The first full run reported **545 passes and one concurrent demo-seed failure**
in 727.61s: PostgreSQL cancelled a blocking advisory-lock wait at its configured
lock timeout. The unchanged seed case passed alone, but the failure is retained
as evidence. Changed seed serialization to bounded nonblocking advisory-lock
polling (30-second deadline, safe `seed_busy`), preserving database timeouts and
writing nothing before acquisition. Three targeted PostgreSQL checks pass in
10.10s, including contention beyond a 20ms lock timeout and a deadline that leaves
the transaction usable and writes no bundle. No test/timeout was weakened.
Final full rerun: **548 passed in 682.01s**, including **342 real PostgreSQL cases**
and 206 non-PG tests, none skipped. Marker collection independently confirms the
342/548 split. No remaining lint/type/format/schema/test failure is hidden by a
waiver, retry-only claim or weakened assertion.

Web/client checks: **48 client/session tests** and negative machine-completion type
cases pass. Schema/client drift, web lint/types/Prettier and production build pass;
the initial long type-case formatting was corrected. Real application regression:
**12 desktop/mobile tests passed in 49.0s** and owned resources were cleaned. Ruff
check/format covers **124 files**, strict mypy **72 sources**. API sdist/wheel builds;
both package wheel imports verify reviewed resources and 42 operations, 33 browser
eligible. Locked/hash-required Python and JavaScript moderate-level dependency
audits report no known vulnerabilities; the separate failed Zeek image scan is not
overridden. No separate prototype/Zeek runtime or remote CI rerun is claimed.

Normal dev upgraded explicitly 0009 → 0010 after stopping only its verified owned
API chain. Original event facts/times/hashes/attribution, job IDs/state, source pins,
users/devices and private bundle remain identical; clock/kind backfill and model
drift checks pass. API restarted hidden as launcher **25852**. Actual bearer HTTP
completion creates one immutable receipt and one additional pending job. Retry and
GET return the identical receipt, competing key is 409, post-completion ingestion
returns the existing event as duplicate, and heartbeat contact/sequence are
unchanged. SQL verifies **one event, one completion and two pending typed jobs**;
audit chain is valid. Live OpenAPI equals the 42-operation snapshot and all
**13 doctor/service checks pass**. No credential values were printed or reset.

Final source checks: **304 text files scanned with zero findings**, **310 inventory
entries**, **58 distinct local Markdown targets exist**, and whitespace check
passes. Staged bytes are checked against the verified files before commit.

AGENTS.md records the user's credential-source restriction for future sessions.
No cable-repository credentials or OpenAI API key were accessed or used. External
AI remains disabled; providing a repository key does not bypass its existing gates.

Focused gate: **41 passed in 83.30s**, covering completion and current event/
migration compatibility. Tests include response loss, post-write commit/audit
failure, immutable/conflicting keys, incomplete/rejected input, closed-source retry,
catalog withdrawal, count/time/owner/credential/job FK constraints, rotation/
revocation/races, independent budgets, clock guards and prior-job backfill without
rewritten facts. Final full, browser, build, scan and normal runtime evidence is
recorded below when complete.

## Remaining acceptance

No job is leased, consumed, marked done or replaced with a fake evaluation. The
worker still needs transactional rule/evidence/alert effects, retry/fencing and
crash/concurrency/finalization tests. Forwarder bounded reader/checkpoint/quarantine,
restart/rotation/response-loss/413/429/auth/disk-full handling, additional native/
scenario inputs and event browser reads remain required. This receipt is one
finite reviewed fixture lifecycle, not full MG-090/live or CP6 acceptance.

The payload authorization and failed Zeek image scan gates remain unchanged.
No packet payload, capture, clinical action, external AI, remote push or deployment
occurs. The goal remains active. Next issues: MG-032/036 forwarder integration and
MG-091/092 durable evaluation, followed by complete rule/window/scenario/workflow
and retained P1/P2/release acceptance.
