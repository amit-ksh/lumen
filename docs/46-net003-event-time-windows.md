# NET-003 event-time evaluation checkpoint

## Scope and implementation decision

MG-043 and the NET-003 parts of MG-031/045/046/047/091/092 are implemented under
[ADR-0025](adr/ADR-0025-net003-event-time-and-positive-snapshots.md), extending
[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md) and
[ADR-0024](adr/ADR-0024-durable-rule-tasks-and-network-matches.md). Affects
FR-006/007/008/009/012/014/018/019/020 and NFR-002/003/004/010/012. This is the
finite reviewed-fixture path; full scenarios, native/live lifecycle, SYS-001,
resource APIs/UI, capacity/restore and release remain required.

NET-003 v1 counts distinct eligible TCP S0/REJ observations from the same source
clock domain, high static device identity and responder tuple in
`(anchor - 60 seconds, anchor]`. Original active policy is required; missing,
inactive or insufficient identity records an explicit not-applicable result.
Five failures produce medium severity and high predicate confidence, separate
from identity confidence and retained event time quality. This says nothing about
intent, confirmed compromise, device internals or clinical state.

Admission records the prior per-source watermark in the ingestion transaction.
The 30-second lateness equality edge is eligible; older events are stored and
explicitly excluded. A future live clock helper excludes skew strictly over 120
seconds without advancing the clock. Current registration is still fixture-only:
registered synthetic time qualifies independently of wall-clock skew, which stays
on the original event. Worker order never reclassifies an admission.

Eligible late inserts recompute affected anchors. Near misses can become positive
under the same evaluation identity. Every increased positive count stores an
immutable snapshot with exact count and five distinct deterministic witnesses;
earlier positive snapshots remain. Missing/corrupt positive witnesses or links
halt acknowledgement with safe retry state rather than inventing evidence.
Equal timestamps all count; ASCII record keys order witness samples. Rolling
counts span grouping buckets; alerts/incidents retain the existing five-minute
grouping and human status/version/assignment/resolution fields.

Interim finalization waits for source event outbox/NET-003 work to catch up and
seals anchors strictly before the running watermark. The completion handler is
claimable only after its children finish; it validates all-record receipt/count/
evaluation bindings and finalizes inclusively to the registered final watermark,
with audit and task completion in one fenced transaction. Failed children remain
visible and do not consume finalizer retries merely while dependencies wait.

Source-clock isolation prevents independent replay/capture epochs contributing
failures to one another. It clarifies the source scope of the existing lateness
policy; alert/incident grouping stays source-independent. Two independent sources
with three failures each do not become a six-failure window. When each source
later qualifies, both can contribute real matches to the same alert group.

## Inspection, plan and changes

Read AGENTS.md, state/roadmap, requirements, detection/scenario specifications,
checklists, backlog and ADR-0009/0013/0016/0022/0024; repository implementation,
detection, scenario and feature-plan skills; source/ingestion/baseline/audit/
worker/schema/contract code and tests; package/task manifests; Git state and
verified owned local services. No other repository or global credential store
was consulted.

Plan: define admission/clock/evidence invariants, add schema and compatibility
backfill, wire deterministic handler/dependencies, author reviewed metadata
scenarios, test actual PostgreSQL boundaries/races/failures and historical
upgrades, then exercise native forwarding, quality gates and commit evidence.

Changed files and responsibilities:

- `0012_failure_windows` and Alembic metadata/head: five constrained temporal
  tables, exact event/evaluation/source/device witness bindings, indexes and
  expanded fixed evaluation reasons. Preserve the frozen catalog and earlier
  migrations. Legacy fixture histories within 30 seconds are explicitly labelled
  backfills; ambiguous wider unrecorded arrival histories fail upgrade atomically.
  Downgrade rejects new admission or executed window history.
- `detection/clock.py`, `temporal_models.py`, `windows.py`: admission, exact SQL
  rolling counts, bounded five-witness snapshots, monotonic promotion, positive
  integrity checks, dependency-aware and final receipt-bound finalization.
- Ingestion calls admission before ACK within its existing transaction. Worker
  dispatch/claim/consequence/CLI supports NET-003 while preserving opaque leases,
  bounded retries, tenant serialization, existing predicates and safe diagnostics.
  `source.windows_finalized` joins the fixed audit action allowlist. No new HTTP
  resource operation or browser privilege is introduced.
- Eight additional reviewed inputs and manifests, each with identical packaged
  copies, extend the original normal fixture to nine scenarios. The original
  bytes/pins remain unchanged. See the exact
  [scenario profile/results](../data/fixtures/metadata-v1/README.md).
- New clock/window tests and extended catalog/worker/source/migration tests.
  Legacy upgrade fixtures run the pre-admission producer in isolated old schemas;
  they do not discard new admission history to make a downgrade pass.

## Actual verification

Final focused temporal/clock/catalog/connection-lifecycle gate: **57 passed in
112.94s**, including **35 PostgreSQL** and **22 non-PG** cases. Earlier focused
temporal gate: 54 in 177.38s; catalog parity 16 in 0.33s; prior worker/source/
upgrade gate 30 in 94.14s; strengthened scenario count assertions 4 in 13.70s.
These overlap and are not added. An earlier complete candidate passed **705 in
1355.62s** before the timestamp/lifecycle follow-ups. Final collection is **707**,
**418 PostgreSQL / 289 non-PG**. Final complete regression: **707 passed in
1096.27s (18:16)**, none skipped, after the metadata and connection-lifecycle fixes.

Evidence covers 4/5/6 thresholds, both failure states, SF/UDP/different tuple/
unknown-origin near misses, exact microsecond lower/lateness/skew edges, equal
timestamps, ASCII witness order, three permitted arrival permutations with
workers between records, late promotion and preserved prior positives/human
resolution, source/tenant separation, grouping-bucket crossing, missing positive
witnesses, early finalization dependencies, concurrent positive workers,
audit/commit/expiry rollback, new-history downgrade guards and safe legacy
backfill/rejection. A scheduled-policy test initially scheduled one second after
the first record, correctly becoming active mid-source; the test now schedules
beyond the entire source interval. Invalid synthetic UID formatting and two test
materialization/import mistakes were corrected without weakening validators.

Ruff check/format **157 files**, strict mypy **92 sources**, frozen OpenAPI/client
(42 operations / 33 browser operations), web lint/types/format/build and **48
client/session tests** pass. Actual desktop/mobile API/PostgreSQL/browser suite:
**12 passed in 42.1s**, including existing keyboard/Axe/safe-string/session gates,
with owned resources cleaned. Both locked dependency audits report no known
vulnerabilities. The already-recorded host pnpm launcher engine notice remains;
project scripts/build use the pinned runtime.

Final review found that an existing positive bucket's evidence timestamps must
refresh even when the newly positive anchor belongs to another bucket. The fix
updates alert/incident server metadata with the new snapshot while preserving
human version/disposition; dedicated real PostgreSQL and native HTTP proofs pass.
One overlapping follow-up run had **18 passes and one Windows socket 10048
connection failure**, not a rule/assertion pass. PostgreSQL remained healthy.
A bounded lifecycle regression first measured **52 physical connections for 50
short transactions** under the scoped fixture's NullPool. It now passes with a
per-schema pool (5 retained / 5 overflow), rollback-on-return and unchanged
search-path/lock-timeout controls; existing concurrency uses up to four workers.
Admin schema setup stays separate, every fixture still owns its random schema,
and cleanup disposes the pool before dropping that schema. Production/global
network settings and tests' transactional/security requirements were not relaxed.

The historical port-exhaustion diagnosis remains an inference: the later socket
snapshot did not capture the failure peak. The actual high connection churn and
safe reuse/rollback regression are measured. See the primary
[SQLAlchemy pooling reference](https://docs.sqlalchemy.org/en/21/core/pooling.html)
and [Microsoft port-exhaustion guidance](https://learn.microsoft.com/en-us/troubleshoot/windows-client/networking/tcp-ip-port-exhaustion-troubleshooting).
The final full suite runs without another PostgreSQL suite alongside it.

API and contracts sdist/wheel builds pass. Wheel inspection verifies all nine
input/manifest pairs and the detection implementation modules byte-for-byte
against verified source; this is not a fresh-machine install or runtime image
release. Commands actually run include `.venv/Scripts/python.exe -m pytest -q
--require-postgres --tb=short`, targeted cases above, Ruff check/format, strict
mypy, `pnpm api:check`, `test:client`, `lint`, `typecheck`, `format:check`, `build`,
`.venv/Scripts/python.exe -m scripts.app_e2e`, locked `uv build` for API/contracts,
all-package/group hash export and `pip_audit -r --require-hashes --disable-pip`,
and `pnpm audit --audit-level moderate`.

Final source checks: **378 text files scanned, zero findings**, **384 inventory
entries**, **65 distinct local Markdown targets exist**, whitespace passes.
Staged normalized bytes are compared to verified files; all eleven earlier
migrations, both lockfiles, original normal fixture/package bytes and the
credential-source restriction remain unchanged. These are local checks, not
remote CI, independent assessment or runtime image release.

## Native local proof

Explicit developer upgrade **0011 → 0012** passed model drift and exact original
event/source/completion/job/task/evaluation/catalog/seed row comparison; the
protected credential bundle bytes remained unchanged. One normal legacy
admission was created explicitly. Only the verified owned API tree was stopped;
it restarted hidden as launcher **16216**. All **13 doctor/service checks pass**.
The two previously pending normal-source temporal tasks complete with no alert.

Actual `.venv/Scripts/python.exe -m mediguard_forwarder --fixture
metadata-v1-failures` reads only the reviewed packaged metadata and sends it to
the actual loopback API/PostgreSQL with the existing protected synthetic sensor
credential. The real worker performs **26 actions**. The new source produces six
anchors with exact counts 1..6, **two positive matches, one medium NET-003 alert
and related incident, two immutable snapshots and ten witnesses**. Both sources
are finalized. A repeated native forwarder run and worker produce **zero new
worker actions** and identical logical counts, with valid audit and unchanged
credentials. Forwarder contact is real contact, not measured capture coverage.

Total developer DB after this proof: **7 events, 2 completions, 9 dispatched
generic jobs, 23 completed rule tasks, 21 evaluations, 1 alert, 1 incident, 2
source clocks, 7 admissions, 6 anchors, 2 positive snapshots and 10 witnesses**.
These are observed reviewed-fixture results, not distinct-event throughput or
complete analyst workflow acceptance. There is no capture, packet generation or
payload probe in this exercise.

A second actual HTTP/worker proof admits six records from the reviewed
bucket-boundary fixture, then its eligible late seventh record. It produces a new
positive in the preceding bucket and new snapshots for existing positive anchors.
The existing group's server timestamps advance while its match count and human
fields stay intact. Finalization and immutable batch replay succeed with zero
new actions on repeat. Latest developer totals are **14 events, 3 completions,
17 dispatched jobs, 45 done tasks, 42 evaluations, 2 alerts, 2 incidents, 3 source
clocks, 14 admissions, 13 anchors, 7 positive snapshots and 35 witnesses**. All
three sources are finalized; audit and the protected bundle remain valid.

## Remaining risks and next issues

Next ready dependency is MG-044/091 SYS-001 durable gap/recovery episodes. Then
MG-053/054/094 authorized raw/evidence/alert/incident APIs and full human workflow,
remaining scenario/administration/UI acceptance and continuously operated workers.
MG-031 native corpus, MG-090 complete source lifecycle, MG-093/099 measured
latency/capacity/fault recovery and MG-067 restore remain required. The exact
30-second fixture permutations do not establish a live/multisensor clock SLA.

Tenant serialization and per-anchor recomputation favor correctness; saturated
failure workloads/capacity and long-term snapshot retention are not measured.
An unavailable/corrupt evidence record deliberately retains pending/failed work;
operator diagnostics/recovery and production DB privileges/independent anchoring
remain required. Privileged SQL can still rewrite history beyond application/FK
controls. This is not independent clinical, compliance or zero-defect assurance.

The rejected payload-sentinel action remains unexecuted and requires explicit new
authorization; MG-107's pinned-image vulnerability findings remain a release gate.
All retained P1/P2 work remains in the roadmap. No OpenAI/cable credential, external
AI, real traffic, device agent/control, push or deployment was used. External AI
stays disabled until repository-specific credentials and existing review gates.
The full application goal remains **active**.
