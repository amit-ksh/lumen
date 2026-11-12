# Repeated synthetic pipeline capacity and latency

Status: locally verified checkpoint65, based on **bacf272**. Final acceptance below supersedes the explicitly historical experiment notes.
MG-031/093/099; NFR-008 and the minimum P0 engineering targets. Apply the
implementation/scenario skills and ADR-0009/0010/0021/0024/0025. Keep all existing
feature commitments and product/external gates.

## Final acceptance,10 November2026

The current source passes1122 functional cases in1860.09s, with the two required
capacity cases selected separately. Complete application browser172 journeys
pass18.3m with owned cleanup; lint/format219 files, strict mypy126 sources,
70/61 API/browser contract drift and both API/contracts distributions pass.
Wheel inspection matches changed runtime/workload bytes. Final source secret
scan and staged inventory are recorded in state at commit.

Four separate1000-record runs across two immutable Linux images meet all
original>=20 records/s and<=5s conservative latency bounds. First image
`d1763e47da0eb5fd2a136febd97c86ac2ef98bb57ff96fdc766ff5d9e84b6468`:
23.335/21.884 records/s; max3.415/3.940s;18 cases107.64s. Final profile image
`897223fa129f789045eb089fb756161cdc68cffb18d0a8de5cdd16d3661496c6`:
21.300/20.320 records/s; max3.913/3.707s;18 cases116.46s. Both include exact
1000 events/3000 evaluations/200 positive rule-key references/two alerts/two
incidents, receipt-bound finalization and fresh-UID reverse replay/audit checks.
The final image uses the documented CMD/CI-style flags; owned containers removed.
This qualifies only the finite ready four-process Linux ASGI/PostgreSQL profile.
Native TCP/capture, cold startup, saturation, other hardware and production SLA
remain unqualified. Remote CI has not run. No failure/target is waived.

[ADR-0036](adr/ADR-0036-independent-worker-head-locks.md) accepts the scoped
key-preserving locks, with canonical positive/temporal rejection, protected
reader/writer fencing, no authority cache and no lock upgrade. Atomic committed
claims and bounded dispatch reads retain the existing consequence fences.

Native source/schema0018 acceptance passes:51tables/514rows exact saved
pre-start digests and private bundle preserved, key/writer compatibility and
protected reader/key-change exclusion, one-transaction empty poll. API17324,
worker8104, preserved web24700;13 doctor checks pass. Actual proof:
artifacts/head-key-native-54b012f528c74138a80f4550783de911.json. Initial scratch
PowerShell guard and developer task-launch failures are retained in state;
installed venv module commands restored healthy services before final proof.
No database reset/reseed, secret overwrite, provider call or other-app stop.

All subsequent experiment sections are historical measurements and decisions.
Their intermediate pending/live labels do not describe current runtime state.
The full retained roadmap and explicit external authorization gates still apply.

## Scope and acceptance

Add one reviewed1000-record hand-authored metadata workload and its identical
packaged copy using the existing closed catalogue/manifest format. All records
use reserved addresses, explicit stable keys, TCP/SF, no inferred service and
zero payload-byte counters. Repeat eight approved-peer/443, one unapproved-peer/
443 and one approved-peer/8443 observations per ten records. With the documented
high static mapping and global TCP443 baseline, expect100 NET-001 and100 NET-002
positive matches in two alert groups/two incidents,800 normal nonmatches and no
NET-003. Keep original fixtures and selection contracts intact.

Use actual HTTP machine admission, durable PostgreSQL and the real fenced worker
in fresh owned test schemas for two independent runs. Each run admits1000 unique
records in bounded batches, completes the finite source, and replays the same
records without adding events/evaluations/matches/alerts/incidents. Verify all
3000 event-rule evaluations and each original source key/fingerprint, current
historical snapshots, source completion, queue drain and tenant audit chain.
Never reset shared databases or disable production limits.

Measure monotonic time around actual batch admission and worker progress. A
batch-submission-to-observed-committed-match duration is a conservative upper
bound on commit-to-alert for each related event, since submission precedes the
event commit. A response/received timestamp is not the event commit boundary.
Report hardware/runtime/DB version, fixture hashes/mode, records/batch, p50/p95/max
and ingestion versus complete pipeline rates separately. Never label an
ACK-to-alert measurement as commit-to-alert or fixture input as native Zeek.

Keep the existing>=20 records/s and<=5s post-commit targets. Record actual failed
targets before any optimization; retain all correctness/fencing/transaction/
audit/tenant/security behavior. Characterization is not saturation, a production
SLA or native capture acceptance. No new dependency or operational wrapper.

## Inspected change surfaces

Closed fixture catalogue and pin tests; source/package fixture profiles; source
registration/batch receipts/completion; actual worker and supported queue drain;
existing historical-configuration and PostgreSQL fixtures; manifests, migrations,
services, requirements, scenario catalogue, risk/traceability and state. No
existing public API shape or database schema change is planned. Existing catalogue
iteration/forwarder selection should accept the additive reviewed descriptor;
byte/pin and all affected consumers must be verified.

## Initial execution

First fixture/pipeline run:16 catalogue tests pass, two pipeline cases fail
before admission with safe503 clock_not_ready (4.80s). The test incorrectly
moved its server clock backward from registered sensor time12:00 to source
06:30. The clock guard correctly refused the rollback; production code/limits
are unchanged. The corrected harness preserves its established receive clock
and the explicit original fixture timestamps/historical baseline. A new full
two-run characterization is in progress. Host CPU observed with approved CIM
read:13th Gen Intel Core i5-13420H,8 physical/12 logical cores. RAM and final
measurements remain to be recorded.

The initial plan's one-incident expectation was incorrect: ADR-0009 and the
existing worker group incidents by the full responder tuple. These two positive
patterns have different responder IP/port tuples and must retain two incidents.
The harness/profile expectation is corrected to two; the existing correlation
rule is preserved. The already loaded characterization retains its original
expectation and will report its actual result before the corrected rerun.
Total installed RAM observed:16852574208 bytes (about15.70GiB). PostgreSQL test
storage is existing Compose tmpfs; Python/network/DB timing remains real.

## Continuation after polling checkpoint64

Checkpoint64 is committed as bacf272 with1112 backend/172 application cases,
static/build/drift/secret/readiness and exact native preservation evidence. The
owned capacity stash b028c7e8638ff20f31f87d51c31b10e93ebe0857 has been reapplied
without discarding its backup. Original source/package workload bytes and pins
are retained. Incident expectation is two, following the full tuple rule.
The repeated test now also requires exact per-rule positive event keys, receipt-
bound window finalization and reverse-order replay with fresh UIDs. These extend
correctness coverage without changing production predicates or performance gates.
Next measurement runs without the concurrent full/backend/browser regressions;
all>=20 records/s and<=5s conservative post-commit targets remain unchanged.

## Corrected Windows baseline,10 November2026

Corrected isolated two-run gate: **2 failed/16 passed in497.54s**, driver23732
terminal1, `artifacts/pipeline-capacity-corrected.log`. Both runs pass all1000
admissions,3000 evaluations, exact200 positive event/rule keys, two alerts/two
incidents, receipt-bound finalization, reverse-order fresh-UID replay, unchanged
fingerprints and tenant audit checks. The actual failure is the full pipeline
rate gate; no correctness assertion or target is removed.

| Metric | Run1 | Run2 |
|---|---:|---:|
| Active admission records/s (excludes worker pauses) |26.433|25.747|
| Complete sequential pipeline records/s |4.236|4.048|
| Batch admission p50/p95 seconds |0.756/0.984|0.772/1.044|
| Submission-to-committed-match upper bound p50/p95 seconds |4.645/5.659|4.940/5.876|
| Upper bound max seconds |5.792|6.136|

These upper bounds include admission and observation overhead, so they do not
establish a measured violation of the true five-second post-commit target; they
also do not prove it satisfied. Active admission rate alone is not a sustained
pipeline throughput claim. All original targets remain open.

Next inspect the same pinned Python/uv Linux runtime colocated with the existing
PostgreSQL test server, to separate Windows/virtualized database round trips from
worker CPU/transaction cost. This is a controlled environment experiment, not a
waiver of the Windows result or an accepted new deployment. Keep the actual
Windows path and all application features. No model/action/clinical boundary,
source schema, production limit or deterministic predicate change is proposed.

## Controlled Linux measurement image

No Dockerfile or Docker context policy previously existed. Add only the pinned
capacity-test image and deny-by-default context allowlist for this experiment.
It includes application source/locks/tests/reviewed fixtures, excluding web/media,
Git, environment/key files, generated data and artifacts. The build asserts
private/runtime directories are absent before locked dependency installation.
Pinned public Python3.13.18-slim-trixie index e48f59cdba69a3cbd9ed2cf0f348d90d45a8d350d98134cf1070bc106ee9ed90
and uv0.13.7 index96f40d3904aad8d0bd010539001d36c8e2188b981e1334471a90c4a1d93bb490
were resolved from registry metadata, linux/amd64. Build/runtime use no API key.

Run nonroot, read-only, capability-free, no-new-privileges, private ephemeral
/tmp and no host data/socket mounts. Share only the existing disposable test
DB's network namespace; explicit loopback5432/mediguard_test credentials come
from this repository and never appear in command arguments/logs. Each pytest
case still owns/removes its random schema; no existing DB/volume is reset.
No containerized developer deployment or accepted performance result is implied.

The initial context rules incorrectly negated parent directories, which also
included their other descendants. Its transfer exceeded522MB and the two owned
build-client processes were stopped before context completion/COPY/install or
image export (driver76605 terminal-1). No application service, image/volume or
source data was removed; no image was pushed. The partial context transfer was
to the existing local Docker Desktop builder, not a remote build service.

Corrected rules negate only exact source/file patterns; the Dockerfile also
copies explicit source subtrees instead of the repository root. A tiny synthetic
scratch-image/local-export proof confirms a nested allowed source is included
while sibling web and generated-data markers are absent:
artifacts/docker-context-pattern-proof.log, one included file. This is a direct
check of the exposed pattern failure, not a new permanent verifier. Private-root
absence assertions remain before locked dependency installation. Rebuild must
show the expected small context and pass those guards before runtime measurement.

## Atomic claim optimization candidate

Linux image build passes with2.21MB context and all private-root/Python/locked-
dependency guards. Its controlled gate fails only throughput:2 failed/16 passed
in220.48s, driver65309 terminal1, owned container removed. Active admission rates
55.574/52.384 records/s; complete rates9.692/9.155. Recorded conservative max
bounds2.423/2.655s are below five seconds for this workload; sustained20 remains
unproved. No Windows/deployment/production or broader capacity claim follows.

Temporary Linux20-record profile passes in5.27s, driver52947 terminal0,
artifacts/pipeline-worker-linux-profile.log; owned container removed. Worker
2.606s,472 claims/1.043s,80 consequences/1.320s,1468 client statements. Real HTTP/PG/worker paths use the existing deterministic injected scenario
clock; latency durations use actual monotonic time. Safe queue-count regression reproduces an active
claim using two statements:1 failed in4.95s, driver77837 terminal1,
artifacts/atomic-claim-reproduction.log.

Apply the detection skill. Replace only the claim's select/ORM-update pair with
one cached typed PostgreSQL UPDATE from a materialized skip-locked candidate,
returning its actual ID/state. Bound tenant/time/new opaque token per execution;
cache no values/results. Keep exact due/order/rule/finalization eligibility,
expired recovery, ten-attempt exhaustion, prior error metadata, opaque fences
and separate committed claim/consequence transactions. No scheduling, rule,
source/model/schema, authority or clinical boundary change. Validate real
concurrency/expiry/rollback/tenant/window/sensor gates before new measurements.

Primary semantics checked: [PostgreSQL18 locking](https://www.postgresql.org/docs/18/sql-select.html)
and [SQLAlchemy2.1 CTE/DML constructs](https://docs.sqlalchemy.org/en/21/core/selectable.html).
They support the chosen primitives; actual PostgreSQL tests establish this code's
behavior. This optimization is unaccepted until those checks and scale gates pass.

Atomic-claim worker/window/sensor target: **103 passed in292.13s**, driver92837
terminal0, artifacts/atomic-claim-targeted.log; includes all30 current worker
cases and unchanged expiry/concurrency/exhaustion/rollback/finalization tests.
Strict mypy126 passes. Separate checkpoint65-atomic image preserves the original
Linux baseline for comparison. New scale evidence is pending; no code/target/
release acceptance is inferred from this narrower gate.


## Shared-head concurrency candidate

Atomic-claim Linux runs retain all correctness checks but miss20:2 failed/16
passed in182.34s, driver17521 terminal1, artifacts/atomic-claim-linux.log.
Complete rates11.603/11.270 records/s; active admission63.286/61.775;
conservative max1.997/2.122s. Owned measurement container removed. No target
waived. Docker Desktop stopped between build and first launch for unknown
reasons. Normal desktop restart restored the engine; the same existing source
and test containers were reused, with no reset or volume deletion. Source
schema0018, seedlab-v1 and51tables/514rows verified read-only; this count check
is not a new all-row-digest proof. Existing native worker reconnected.

[ADR-0036](adr/ADR-0036-independent-worker-head-locks.md) proposes shared heads
only for dispatch and conservatively hinted independent negative NET-001/002
v1 tasks. Canonical evaluation stays authoritative and rejects a positive
under a shared hint before writes. NET-003/finalization/SYS and positive
aggregation remain exclusive. Real two-worker barrier reproduction fails
with BrokenBarrierError in5.20s; corrected concurrent check passes in2.59s.
Full safety/tenant/lease/window/sensor and application checks remain pending.

After safety tests, measure four existing worker actors via a standard persistent
thread pool, without adding a production worker manager. Each uses real
run_batch and the same full tenant scan. Join all actors and assert zero failures,
unsupported work and a final idle, zero-action drain for every batch; retain all
exact result/replay/finalization/audit and>=20/<=5 gates. Include pool/drain/
observation overhead in rate and latency bounds. Report worker count/model.
This measured configuration does not imply native production concurrency,
Windows capacity or release acceptance.


Affected worker/window/sensor gate:106 passed in246.70s, driver91268 terminal0,
artifacts/shared-head-broad-targeted.log. Includes all33 worker cases and the
existing temporal/sensor suite. Initial worker run had32 passes and a test-only
ApiError attribute assertion failure (69.24s); corrected two safety checks pass
in4.73s before the complete106-case run. Full219-file lint/format and strict
mypy126 pass. Four-thread measurement runs only after those database tests
finish, with no simultaneous backend/browser/build workload. Image index
cf75340c68fa3d574fd3102ad1b20d43973ee45f1f80e074f3b7ce162bae703e.


First four-thread run completes correctness/replay/audit and reports10.053
records/s, active admission56.948 and conservative max2.451s. It fails the
unchanged20 target. The second case is still running. Next controlled comparison
uses four spawned worker processes, each owning its own new one-connection pool
in the same validated test schema. No parent engine/session is forked/shared.
Pool startup and shutdown remain inside measured total time; initial startup
also remains inside the first batch latency bound. Same real run_batch full
tenant enumeration, budgets, barriers and correctness/performance gates apply.
No new runtime worker manager is added. See primary
[SQLAlchemy pool/process guidance](https://docs.sqlalchemy.org/en/21/core/pooling.html#using-connection-pools-with-multiprocessing-or-os-fork).


Four-thread result:2 failed/16 passed in211.19s, driver44350 terminal1,
artifacts/shared-head-linux.log; owned container removed. Both full correctness
checks pass, rates10.053/9.633 and conservative max2.451/2.466s miss20.
Sequential identical-process comparisons now run against both preserved image
indices (atomic42f0c315..., sharedcf75340c...). A temporary copy of the same
benchmark is interpreted in each container's private /tmp; source images remain
unchanged and no host mount is added. Explicit pytest fixture plugins retain
the same owned-schema setup/cleanup. First atomic process case reports15.600
records/s and max6.409s, including process startup after first admission;
correctness/replay/audit passes. These are failures of the original gates,
not accepted steady-state or cold-start latency. Full comparisons pending.


## Concurrent steady-service measurement plan

Both serial-admission process comparisons fail20 with only a small shared-hint
change; keep the simpler atomic worker preferred pending evidence. They start
workers after first admission and drain every batch before another admission,
so they characterize that serialized harness, not concurrent service operation.
Retain their actual failures. A second harness now starts four real existing
follow loops, proves four distinct process IDs have initialized their own test
pools and observed an idle queue before admission, and reports startup separately.
No parent engine/session crosses processes. Existing one-second polling and
full tenant enumeration/budgets remain. No new production worker manager.

Admit at most three20-record batches awaiting committed positive references.
Observe the exact four rule/key match references per batch through actual
AlertMatch/evaluation/event joins, with all tenant/source scopes and a201 bound.
Submission-to-observed-match durations remain conservative upper bounds. No
producer pacing is set to a desired result; pending work is bounded and its
backpressure is included. Total first-phase rate includes all admission,
observation/backpressure and complete4000-job drain; source finalization and
reverse fresh-UID replay remain exact afterward. All>=20/<=5 assertions stay.
Cold startup failures remain recorded and no cold-start SLA is claimed.
Worker readiness is setup, as API/configuration readiness already was.

Temporary comparisons explicitly select the repository pytest configuration to
correct the seven unknown-marker warnings from their /tmp-only discovery path.
No production budget, rule, input, tenant or correctness assertion is weakened.


Atomic concurrent cases:2 failed in136.37s, driver59064 still comparing the
shared image sequentially; artifacts/atomic-concurrent.log. Rates16.976/17.249,
conservative max5.178/4.835s, startup4.492/4.749s separately recorded. Both
complete exact correctness/replay/finalization/audit;20 remains unproved.
A dispatch-read regression is prepared for the existing three repeated frozen
rule lookups plus three existing-task lookups. Run its real worker reproduction
after isolated scale measurement, then consolidate each set in one bounded
transactional read while retaining per-definition digest validation, original
task snapshots, unique keys and all atomic dispatch/lease/tenant gates. Do not
cache database facts or change scheduling/locks to remove this read overhead.


## Latest evidence and pending dispatch gate

Cold process comparison:2 failed in137.36s atomic,2 failed in131.66s shared,
driver52458 terminal1, owned containers removed. Rates15.600/15.453 versus
15.955/16.439; max bounds6.409/5.814 versus5.606/5.935. Seven unknown-marker
warnings from temporary discovery are corrected by explicit repository config
for the subsequent concurrent runs.

Ready concurrent comparison:2 failed in136.37s atomic,2 failed in124.25s shared,
driver59064 terminal1, owned containers removed. Rates16.976/17.249 versus
18.881/19.177; max bounds5.178/4.835 versus4.583/5.962. All exact correctness,
replay/finalization/audit checks pass. The extra lock hint still does not meet
acceptance; retain the simpler alternative for comparison. No target waived.

Dispatch real-worker reproduction:6 reads rather than2,1 failed in2.72s,
artifacts/dispatch-reads-reproduction.log. Shared validation now checks freshly
queried frozen rows through the same digest/body integrity function. Dispatch
queries the at-most-three required catalogue rows and the at-most-three existing
tenant/parent/rule/version keys once each, then creates missing original tasks.
No database-fact cache or new scheduler. Corrected regression:1 passed in2.66s,
artifacts/dispatch-reads-corrected.log; exact three tasks, full normal outcomes
and audit chain pass. Strict mypy126/touched lint pass.

Broader tests and local image build were initially not executed because automatic
approval review hit a usage limit, not because they were deemed unsafe. Retry
was stated17:52; after authoritative18:01, normal review approved the same two
actions. Test driver60038 and image driver96357 are running. New scale, complete
backend/browser/native/scans and checkpoint acceptance remain pending.


Dispatch broad gate completes:107 passed in354.10s, driver60038 terminal0.
Frozen-catalogue corruption now covers all three required definitions, including
late failure after earlier task preparation:3 passed in11.16s, driver10098
terminal0. Catalogue16 passes1.01s;528-source secret scan zero findings,
driver49302 terminal0. Pinned dispatch image5291b79df39db162b36d27268df300f18bc7f28dd43684db6f8b62e9b9bb3235
builds, driver96357 terminal0,89.46kB incremental context, guards pass.

Its four-worker measurement fails:2 failed/16 passed in162.81s, driver60631
terminal1, owned container removed. Rates14.823/14.834, active admission
36.822/35.548, conservative max5.575/5.875s; exact correctness/replay passes.
No performance gain or specific cause is inferred. Post-run host snapshot has
895668KiB free physical memory, WSL4459MiB working set, Balanced power. No
service/user-process stop, settings change or DB/volume reset. Attempted
in-container diagnostics arrived after container removal, so no counters were
obtained from that attempt.

Next controlled six-worker comparison changes only the actor count/report in a
temporary benchmark copy. Same image, owned-schema isolation, full two-tenant
scan, existing follow loop, bounded pending work and all exact/gate assertions.
Resource snapshots before/after add quota/throttling/pressure/OOM/VM memory and
child CPU usage as ignored artifacts, not a production diagnostic subsystem.
Driver39019 is live. Initial VM MemAvailable6221448KiB, swap unused, no CPU
quota/throttled periods/memory PSI/OOM. That does not prove host memory pressure
caused the slow four-worker measurements. Source and all native services remain.


## Key-preserving writer/independent-work lock candidate

Six actors do not help:2 failed in179.98s, driver39019 terminal1, owned container
removed. Rates12.500/14.409, max bounds6.257/5.291s; all correctness checks pass.
Recorded after counters show no quota throttling, swap, memory PSI or OOM. VM
available5989276KiB. Child CPU387.501 user/34.503 system over187.431s launcher
wall is a diagnostic, not accepted throughput; PostgreSQL runs in its separate
existing container. Do not infer a specific resource cause from these snapshots.

Actual HTTP reproduction under a held independent negative worker returns503
while deletion is correctly blocked:1 failed in11.42s, driver6232 terminal1.
[ADR-0036](adr/ADR-0036-independent-worker-head-locks.md) specifies the next
refinement: writers/direct append use NO KEY UPDATE, protected authority readers
and verification keep SHARE, independent workers use KEY SHARE. All head-lock
sites and19 helper sites inspected. Head identity remains protected, writers
remain mutually exclusive, canonical positive guard prevents audit/consequence
under an independent lock, and no lock upgrade occurs. No session/user/sensor
or domain row-lock mode changes. Invalid write-plus-key-only is rejected.

Corrected PostgreSQL/HTTP target:4 passed in14.67s, driver43924 terminal0;
admission audited under held worker, deletion lock timeout SQLSTATE55P03,
parallel negatives, misleading-positive rollback and missing-head safety.
Protected actual authenticated read remains503 while non-key writer held and
200 with same session after release:1 passed in4.12s, driver30888 terminal0.
Import-order lint issue corrected; full219-file lint/format and strict mypy126
pass. Full functional backend67015, real browser12908 and pinned image34088
are now live. Functional backend explicitly omits only the two capacity cases,
which must run separately on the isolated Linux profile after all concurrent
correctness/build work ends. No threshold/input/tenant assertion is removed.
Native API and worker remain on checkpoint64 until acceptance and must both
reload the accepted revision; worker-only reload cannot establish this profile.


## Complete browser and current full-functional review

Current key image builds asd1763e47da0eb5fd2a136febd97c86ac2ef98bb57ff96fdc766ff5d9e84b6468,
driver34088 terminal0. API/browser drift current70/61, driver45963 terminal0.
API/contracts source/wheels build65602 terminal0; ZIP bytes match changed runtime
modules and reviewed workload/manifest hashes. Complete browser **172 passed
in18.3m**, driver12908 terminal0, no retries/flaky summary, owned cleanup passes.

Original1121-case functional run67015 is still active, one failure reported.
Audit reader/writer test observer matches literal FOR UPDATE and misses intended
NO KEY UPDATE; actual focused reproduction fails9.99s. Same old observer in
summary/archive fails12.00s. Corrected tests detect the intended writer and use
pg_blocking_pids to prove actual held-reader blocking before release. Keep all
original head-sequence/count and before/after inventory/HTTP assertions. Both
corrected cases pass2 in10.48s, driver43110 terminal0; touched lint passes.
Original full imported old observer functions, so finish it, investigate any
additional failures, then rerun the current complete functional gate. No clean
full pass or performance acceptance is inferred. Runtime code stays unchanged
by these observer fixes; browser proof remains applicable.

Same-agent read-side review finds events/monitoring do not project mutable
raw task/evaluation counters; investigation evidence joins positive matches,
which KEY SHARE negative work cannot create. NET-003/finalization/SYS and
audited writers retain their mutual exclusion. Atomic dispatch/task commits
preserve finalization readiness checks; audited admission cannot insert new
events while those temporal writers hold their head lock. This reasoning
complements actual regressions and is not independent security assurance.


## Observed key-lock capacity pass and final gates

First full functional run ends2 failed/1119 passed in2845.03s, driver67015
terminal1; only the two reproduced old SQL-text observers fail. Corrected
PostgreSQL blocking tests retain their semantic assertions; new forced key-only
temporal-handler rejection passes3.28s with intact lease and later normal
completion. No production change follows these test corrections.

Isolated imaged1763e47... passes **18 cases in107.64s**, driver53533 terminal0,
artifacts/head-key-lock-capacity.log. Runtime SHA256 asserts exact host/image
content for audit/service.py, auth/session_service.py and detection/worker.py.
Owned container removed. Two1000-record runs meet original gates:

| Metric | Run1 | Run2 |
|---|---:|---:|
| Complete first-phase pipeline records/s |23.335|21.884|
| Active admission records/s |52.412|49.216|
| Conservative post-commit bound p50/p95 seconds |2.251/3.291|2.376/3.273|
| Conservative bound max seconds |3.415|3.940|
| Four-process readiness/startup seconds, excluded setup |4.298|4.309|

Exact original keys/evaluations/groups/finalization/reverse fresh-UID replay/audit
all pass. Same four existing follow actors, one-second polling, two fixture
tenants and bounded pending batches; no concurrent backend/browser/build load.
No quota throttling, memory PSI or OOM. Finite Linux ASGI/server-worker proof
does not establish native TCP/capture, cold-start guarantees, saturation, new
hardware or production SLA. Keep all earlier failed profiles and external gates.

Capacity is explicitly marked as a separate required hardware profile. The mg
test/test-db commands select all non-capacity tests, and CI requires the pinned
image's exact capacity command after its complete functional gate. No predicate,
assertion, dataset, production bound or target is relaxed; no continue-on-error.
Collection proves1122 functional and2 capacity out of1124 total. Plain pytest
still collects both. YAML parses; GitHub's documented job.services.postgres.id
selects only its created test service namespace. Remote execution/runner capacity
remain unverified. A final profile image is building31762 before an isolated
repeat of that exact command and the final full functional run.


## Repeat the qualified profile from Windows

The current required resource profile also includes the two real ENOSPC cases
from [checkpoint75](75-forwarder-disk-full-recovery.md), after the unchanged
throughput/latency tests. Supply the explicit private4MiB /spool mount below;
the storage cases fail closed without it. Original measurements above remain
historical evidence, not a new result from this extended recipe.

From the repository root, after the normal locked setup and
`python scripts/mg.py infra-test-up`, build the source-only profile and run it in
the existing test database's network namespace. This reads only this repository's
test DB configuration, forwards that value by environment name, and inherits
only the existing named runtime allowlist. It never forwards provider credentials.
The container is nonroot/read-only/capability-free with private ephemeral /tmp;
each case creates/removes its own random schema. Existing databases/volumes remain.

```powershell
docker build --file infra/docker/capacity.Dockerfile --tag mediguard-capacity:local .
@'
import json, re, shutil, subprocess
from dotenv import dotenv_values
from sqlalchemy.engine import make_url
from scripts.app_e2e import browser_environment

docker = shutil.which("docker")
assert docker
env = browser_environment()
compose = [docker, "compose", "--env-file", ".env.test", "-f", "infra/compose/test.yaml"]
cid = subprocess.check_output(compose + ["ps", "-q", "db-test"], env=env, text=True).strip()
assert re.fullmatch(r"[a-f0-9]{64}", cid)
info = json.loads(subprocess.check_output([docker, "inspect", cid], env=env))[0]
assert info["Name"] == "/mediguard-tests-db-test-1"
assert info["Config"]["Image"] == "postgres:18.6@sha256:3a4264520e121176619f54ff867d12774bc81e95e7b84db58d63bccdb6144b81"
assert info["Config"]["Labels"]["com.docker.compose.project"] == "mediguard-tests"
assert info["Config"]["Labels"]["com.docker.compose.service"] == "db-test"
assert info["State"]["Health"]["Status"] == "healthy"
url = make_url(dotenv_values(".env.test")["TEST_DATABASE_URL"])
assert url.drivername == "postgresql+psycopg"
assert url.host in {"127.0.0.1", "localhost"} and url.port == 55432
assert url.database == url.username == "mediguard_test" and not url.query
env["TEST_DATABASE_URL"] = url.set(port=5432).render_as_string(hide_password=False)
subprocess.run([
    docker, "run", "--rm", "--pull", "never", "--read-only", "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges",
    "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=512m",
    "--tmpfs", "/spool:rw,nosuid,nodev,noexec,size=4m,mode=0700,uid=65534,gid=65534",
    "--network", "container:" + cid, "--env", "TEST_DATABASE_URL",
    "mediguard-capacity:local",
], env=env, check=True)
'@ | .venv/Scripts/python.exe -
```

Both repeated workload cases must run and meet all original assertions. The image
also checks the17 current catalogue cases and two real disk-full CLI cases,
21 cases total. Functional verification remains
`python scripts/mg.py test-db` (all1130 non-capacity cases at checkpoint68), plus
real browser/build/security gates. CI requires both profiles; its service ID is
provided by [GitHub's job context](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts#job-context).
Remote runner execution and hardware qualification are not established by this
local recipe or static workflow validation.
