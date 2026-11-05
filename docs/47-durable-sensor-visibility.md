# Durable sensor visibility checkpoint

## Scope and inspected sources

MG-044 and the sensor portions of MG-012/045/046/047/091/092 implement SYS-001
under [ADR-0026](adr/ADR-0026-durable-sensor-visibility-episodes.md), extending
[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md) and
[ADR-0014](adr/ADR-0014-sensor-credentials-and-heartbeat-contact.md). The affected
requirements are FR-006/007/013/014/018/019/020 and NFR-002/003/004/010/012.
All roadmap commitments remain; this checkpoint does not complete a sprint or
the full application. Authorized evidence/workflow APIs and their light Hugeicons
UI are the next dependency, MG-053/054/094.

Inspected AGENTS.md, implementation state/roadmap, issue backlog, rules/contracts,
environment manifests/Compose, migrations, sensor service/receipt constraints,
existing worker/leases, migration/tenant/audit tests and applicable project skills.
Preserved all existing uncommitted SYS work. At resumption Docker/API/web were
stopped: the first new PostgreSQL run failed at connection setup, before any
rule executed. Started the installed Docker Desktop and existing Compose services;
no volumes, credentials or seed were reset. The code then passed the initial three
real PostgreSQL cases in 5.72 seconds.

## Behavior and data model

Age exactly 180 seconds is not overdue. Enrollment and each accepted immutable
heartbeat receipt schedule their first overdue instant at +180 seconds and one
microsecond. Every receipt also queues an immutable predecessor/receipt evaluation,
so a full missed interval and recovery during worker downtime is retained.
An old duplicate acknowledges its original receipt without scheduling or refreshing
contact. Only the exact next accepted receipt records recovery. Contact and declared
capture mode do not establish measured capture coverage or device identity.

Each tenant/sensor/predecessor sequence has one episode, one low severity alert
and one sensor investigation incident. Evidence confidence is high for the exact
server-time predicate; device identity confidence stays unknown. Enrollment grace
is explicit. Detection time and recorded recovery time remain separate, including
historical recovery discovered later. Human status, version, assignment and
resolution are preserved. A later gap creates a separate episode.

Migration `0013_sensor_gaps` adds six tables: visibility clock, timer, receipt job,
episode, sensor alert and sensor incident. Composite ownership and exact receipt/
sequence/time FKs constrain evidence. Explicit non-null recovery/superseding
sequence checks prevent a MATCH SIMPLE null from bypassing those FKs. Existing
network catalog definitions stay byte-for-byte unchanged; SYS-001 gets its own
frozen version/digest. Network tables cannot accept SYS rule bindings. Corrupt
legacy current/predecessor/first-receipt facts halt migration for review.

Pending unexecuted schedules can be reconstructed on a migration round trip;
any executed/attempted job, timer, episode or visibility-clock history blocks
history-removing downgrade. All old migrations remain unchanged. Tenant-first
serialization, bounded attempts, expiring opaque leases and transactional effects/
audit/acknowledgement apply to sensor work. A successful evaluation advances a
server-time high-water mark; new contact/evaluation before it fails safely while
already acknowledged duplicates retain their original receipt.

## Ordering correction and continuous operation

A deliberately added ordering regression failed with the unique open-episode
constraint: an old episode remained open while its accepted recovery job was
pending and a later timer ran first. The timer now reconciles that episode against
its exact next immutable receipt before creating the later interval. Both effects
and audit commit together. The pending/leased receipt job later confirms the same
idempotent consequence; the timer never acknowledges somebody else's job.
The regression then passed. This preserves the single open-episode constraint.

The worker rotates among network evaluation/routing, heartbeat evaluation and
due timers. `worker` remains finite; `python scripts/mg.py worker-follow` explicitly
runs continuous bounded tenant pages with polling and safe infrastructure backoff.
Job-budget truncation resumes at the first unvisited tenant. Queue priority rotates
once per full traversal, avoiding synchronization between page and queue counts.
Only visited tenant statistics are aggregated. Future timers are scheduled work,
not immediate backlog. Unchanged idle traversal summaries are quiet; failed work
remains visible. No external broker or provider is involved.

## Actual verification

Focused sensor/foundation/network worker gate: **76 passed in 138.73 seconds**.
Final five added clock/retry/resolution/corrupt-migration cases: **5 passed in
9.39 seconds**. CLI gate: **13 passed in 1.45 seconds**. These are separate runs,
not a claimed single combined run. Covers microsecond edges with/without prior
contact, duplicates, historical/reordered intervals, timer overtaking recovery,
heartbeat/lease fencing, two workers, tenant/fact/FK negatives, missing schedules,
expiry/audit/commit rollback, clock high water, exhausted attempts, resolved human
incidents, legacy backfill/model drift and guarded downgrade.

The candidate full run completed **749 passed, two failed in 1200.54 seconds**.
Both failures were historical baseline/source seed fixtures invoking today's
sensor producer against revisions 0006/0007, where SYS schedules did not exist.
Those tests now explicitly reproduce their historical producer only inside the
old-schema context; all original preservation/audit/drift assertions remain.
The same correction applies to the earlier revision-0005 foundation test.
Corrected seed tests plus both previously-seen/never-seen timer-overtaking
branches: **4 passed in 8.56 seconds**. No application error or assertion was
suppressed. Final full run: **752 passed in 1186.40 seconds (19:46)**,
including **456 PostgreSQL and 296 non-PG cases**, none skipped. No optional
dependency or test exclusion was added. All twelve earlier migrations, both lockfiles, AGENTS.md, frozen
OpenAPI and all previously reviewed fixture inputs remain unchanged.

Ruff check and format: **162 files**; strict mypy: **95 source files**, pass.
Frozen OpenAPI and generated **33 browser operations** remain current. No endpoint
or UI exposure is added by this internal detection checkpoint. Real application
browser/accessibility gate: **12 passed in 44.2 seconds** across desktop/mobile,
with owned synthetic schema/services/credentials cleaned. Source secret scan:
**385 text files, zero findings**; inventory **391 entries** and **67 distinct local
Markdown targets exist**. The prior Zeek image scan remains failed separately.

## Native preservation and running service

The existing developer DB upgraded **0012 to 0013**. Before any worker ran,
digests proved exact preservation of **353 domain/infrastructure rows across 37
original tables** (excluding the expected Alembic revision change), including
**five original heartbeat receipts**, and the private MediGuard bundle.
The three original network rule definitions were preserved; model drift check
reported no new operations. No credential bytes were printed or committed.

A finite real worker performed **six actions**: five backfilled receipt jobs and
the current overdue timer. The stored receipt intervals yielded **four episodes**,
including **three historical recoveries** and one current gap. An owned continuous
worker then processed an actual loopback HTTP heartbeat, sequence six, recovering
the existing gap without changing its human disposition or adding an episode.
Audit and private bundle remain valid. At that point all **13 doctor/service
checks passed**. API launcher **3588**, initial web launcher **19876**, continuous
worker launcher **392**; process ownership was checked before maintenance.

The next real deadline created a fifth episode with observed local detection
delay **0.574967 seconds** after its +180 seconds/+1 microsecond start. Actual
HTTP sequence seven recovered that episode. Replaying sequence six returned its
original receipt without refreshing contact or adding work. Unrelated original
domain rows, audit and the private bundle remained verified; authenticated HTTP
intentionally updates contact, audit and hash-only rate-limit buckets. This is one
local deadline measurement, not a production latency/capacity guarantee.

Frontend lint/types/format, **48 client tests** and production build passed.
The verified owned web process tree was stopped for the build and restored as
launcher **27896**. API remains **3588**, continuous worker **392**; all 13 service
checks passed after restoration. The API distribution builds and all **71 Python
module bytes** exactly match current sources. JavaScript and exact hash-locked
Python dependency audits report no known vulnerabilities. The first Python audit
invocation used an invalid flag combination and did not run; corrected local and
CI-equivalent locked audits passed. Editable workspace packages are covered by
source review/tests, not represented as third-party vulnerability results.
A real infrastructure proof stopped only the developer PostgreSQL container,
observed API readiness 503 and the existing worker's fixed unavailable error,
then restarted the same volume. The same worker automatically reconnected;
all database row digests were identical and readiness returned 200. The separate
test DB stayed running. The first probe mistakenly indexed newline-normalized
text with a byte offset and reported a false missing log event; its finally block
restored the DB and actual worker logs showed reconnection. Correcting that probe
cursor produced the passing end-to-end proof. No application error was hidden.
Synthetic fixture heartbeat contact is not live capture coverage.

At final verification the lab contains **14 network events, 45 done network
rule tasks, 42 network evaluations, two network alerts/incidents**, unchanged.
Sensor totals are **seven receipts, seven done receipt jobs, three done timers,
six episodes/alerts/incidents**, with valid audit. The sixth interval is the
expected later stale fixture sensor after contact stopped; the worker does not
invent ongoing heartbeats. None of this supplies an analyst read/workflow API.

Final source verification: **35 staged files** match their verified normalized
workspace bytes. All twelve earlier migrations, AGENTS.md, both lockfiles,
frozen OpenAPI and previously reviewed fixtures remain unchanged. Source scan
reports **385 files and zero findings**; inventory **391 entries**, **67 existing
local Markdown targets**; whitespace check passes. No private/generated artifact
or unrelated path is staged. See Git log for the checkpoint commit identifier.

## Risks and next issues

MG-053/054/094 must implement authorized event/evidence/alert/incident APIs and
human workflow for both network and sensor kinds, then full dashboard/admin UI.
Complete scenarios/native/live lifecycle, MG-093/099 latency/capacity/recovery,
MG-066 retention, MG-067 restore and all release/P1/P2 commitments remain required.
Tenant serialization favors integrity; multi-tenant saturation and production
clock operations are not established by small local cases. Missing/corrupt
facts deliberately retain failed work for operator review. Timer/receipt history
and deployment orchestration still need production operational acceptance. One
timer is retained per accepted heartbeat, including superseded history; MG-066
must define safe bounded retention for receipts, jobs, schedules and referenced
episodes before production scale. No implicit purge is introduced here.

The previously rejected payload probe remains unexecuted; no retry/bypass was
attempted. MG-107/R-029 image vulnerability findings remain an external release
gate. No OpenAI key from cable, another repository, global environment/profile/
credential store was accessed or used. External AI remains disabled until explicit
MediGuard credentials and existing enablement/review gates. No real traffic,
packet payload, device-side agent/control, remote push or deployment was used.
The full application goal remains **active**.
