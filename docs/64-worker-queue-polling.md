# Bounded worker queue polling overhead

Status: locally verified checkpoint64, based on **c09803b**.
MG-091/093/099; NFR-002/004/005/006/008. Apply implementation/scenario skills,
ADR-0009/0024/0025/0026 and retain every feature and external gate.

## Evidence and minimal correction

A new1000-record workload initially passed16 catalogue cases but its two pipeline
cases failed an incorrect one-incident expectation after actual1000-record
admission, rule processing, completion and duplicate replay. The existing full
responder-tuple grouping correctly yielded two incidents. The next workload
increment corrects that harness; these runs do not establish final capacity.
Their log is `artifacts/pipeline-capacity-characterization.log`:2 failed/16 passed
in677.21s, driver85470 terminal1. An earlier harness rollback was safely rejected
before admission; neither failure is a changed product predicate.

An owned20-record cProfile run (`artifacts/pipeline-worker-profile.log`) passed
in9.14s and measured6.484s in run_batch:162 run_one calls,472 claim calls,
4.269s cumulative claim time and1.107s constructing143 identical SQL predicate
expressions. Independent read-only loopback SELECT p50/p95 is0.833/1.374ms;
checkout/query/rollback p50/p95 is2.895/3.983ms. These measurements were concurrent
characterization, not saturation or production guarantees.

The targeted real PostgreSQL regression reproduces four transactions for an
empty tenant poll where one suffices:1 failed/1 passed in5.21s,
`artifacts/pipeline-empty-poll-reproduction.log`, driver70959 terminal1. Its
separate positive case proves a rotated queue scan commits a visible lease
before beginning consequence work.

Reuse the existing claim body in a session-local helper. Public single-queue
claim keeps its own transaction. The four-queue run_one scan uses one transaction
until it finds its one lease, then commits before the unchanged separate fenced
consequence transaction. Empty checks lock no queue row. Current tenant scope,
queue rotation/order, due clock per check, skip-locked concurrency, version/spec,
expiry, attempts, failure/backoff, atomic consequences and audit remain intact.
Cache only the parameterless SQL expression tree for the immutable claimable
predicate. It contains model columns/aliases, never tenant values, rows, sessions,
authority decisions or query results; SQL still runs for every check.

## Gate and remaining work

Inspect every claim/complete/run_one and predicate caller, current manifests,
migrations, services, tests and affected ADRs. Require the new real transaction/
lease tests plus existing dispatch, expiry, concurrency, historical window,
sensor/fairness, rollback, tenant/spec and full backend regressions. Reprofile
an owned20-record batch after target regressions finish; do not infer capacity
from profiler overhead. Static/type/format/build/drift/secret checks and actual
native preserved-state proof precede the checkpoint commit. No schema/API,
provider, packet, capture or clinical-control boundary change.

The unaccepted1000-record input and performance test are a separate next
increment (checkpoint65, MG-031/093/099). Keep its original targets and all P0/P1/P2
features. This polling correction alone is not a release or capacity acceptance.

## Actual target regression and diagnostic redaction

Corrected worker/window/sensor/profile target: **103 passed in264.21s**, driver30350
terminal0, `artifacts/pipeline-worker-correction.log`. The included20-record
profile uses1,157,470 calls versus2,196,979 initially, and488 transaction-context
entries versus1108. Observed wall time remains6.483s versus6.484s under different
concurrent conditions; no throughput improvement or capacity target is claimed.
The new empty-poll/committed-lease cases pass with the original concurrency,
expiry, windows and sensor assertions intact. Temporary profiling test is removed
only after completion; no permanent profiler or operational wrapper is added.

Failure review also found AuthEnvironment's generated repr includes its ephemeral
password/hash. A safe test checks the representation without printing values:
**1 failed in1.76s**, `artifacts/test-diagnostics-reproduction.log`; after marking
only those two dataclass fields repr=False, **1 passed in1.76s**,
`artifacts/test-diagnostics-corrected.log`. Runtime authentication is unchanged.
The test helper now preserves the existing no-secret-diagnostics boundary.

The separate unfinished capacity files are preserved in a named Git stash,
**b028c7e8638ff20f31f87d51c31b10e93ebe0857**; its exact paths/OID are also in
`artifacts/capacity-pending-stash.json`. They are absent while running the complete
polling-checkpoint gate. Restore this exact owned stash after checkpoint64's
commit and continue checkpoint65; do not discard it or other user stashes.

## Complete checkpoint acceptance

Complete backend: **1112 passed in1885.91s (31m25s)**, no skips, driver15359
terminal0, `artifacts/worker-polling-full-backend.log`. Collection confirms682
PostgreSQL/430 other cases. Complete desktop/mobile application: **172 passed
in9.8m**, zero retries, driver93120 terminal0, `artifacts/worker-polling-app.log`;
actual11 admissions/11 duplicates/two completed sources/49 fenced actions prepare
its isolated real scenario. Owned resources are cleaned. Backend and browser
checks ran concurrently in separate owned schemas; these are correctness gates,
not isolated performance measurements.

Ruff lint/format218 files, strict mypy126 sources, API source/wheel distribution
and unchanged70/61 contract drift pass. Source secret scan519 text files has
zero findings. Project Node24.22.2 is confirmed; the known pnpm launcher notice
about global22 does not change its selected script runtime. Web source/contracts
and dependencies are unchanged, so checkpoint62's production web build,246 client
and checkpoint60's dependency audits are retained, not claimed as repeated.

After those gates, verified and replaced only the owned worker tree. Actual
native new-code idle scan uses one transaction; supported queues remain idle.
Read-only repeatable-read canonical snapshots prove all **51 tables/514 rows**
and private seed bundle are unchanged. Schema0018, API7656/web24700 and existing
source/test databases/volumes remain; new worker launcher is24344. Actual proof:
`artifacts/worker-polling-native.log`, `worker-polling-native-proof.json` and
`worker-polling-native-pids.json`, driver7923 terminal0. All13 doctor/service
checks pass afterward. No migration, reseed, dependency or domain/rule change,
provider egress, packet/payload input, deployment or push.

Updated this record, ADR-0024, risk/test/traceability/backlog/roadmap/sprint/state
and tracked inventory. Staged contents are reviewed before the separate commit.
Next: restore the exact owned checkpoint65 stash and complete the corrected
repeated1000-record workload and unchanged rate/latency acceptance. MG-093/099,
image/payload/provider/customer/production and all retained P1/P2 gates stay open.
This local polling checkpoint is not an application-complete or release claim.
