# Checkpoint101: Prolonged PostgreSQL outage recovery

Status: scoped native local recovery acceptance verified; full release remains open.

MG-099/031/033/037/093; FR-004/005/006/014/016/018/019;
NFR-003/004/005/012; R-007/022/027. Extends
[committed/in-flight recovery](74-inflight-postgresql-recovery.md) and preserves
[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md),
[ADR-0029](adr/ADR-0029-human-investigation-workflow.md) and the full
[retained roadmap](28-implementation-roadmap.md).

## Scope and plan

Extend the existing real installed API/worker/forwarder journey and uniquely owned
PostgreSQL container/volume. Keep the four brief cases and add four prolonged
cases: NET-001/NET-003, each with committed/in-flight admission interruption.
After the later committed-state database crash is observed, hold that same owned
database down for at least90 real monotonic seconds. Sample at least three times:
API/worker stay alive; liveness200; schema readiness503; authenticated read503 with
no replacement cookie; the original user cookie remains; one bounded worker
unavailable signal rather than repeated logs. Then restart that exact database
and require the same API/worker/session to recover without manual process restart.

Retain every existing original batch/checkpoint/receipt identity, zero partial
admission, lease/fence/evidence, human version/status, tenant, replay and audit
assertion. No retry/backoff/lease/budget/timeout weakening, fake clock for outage
duration, mocked connection failure or new production component is planned.
If actual end-to-end execution exposes a production defect, preserve its red
before making the smallest corresponding correction.

Before faults, verify existing label/image/port/volume ownership as the original
fixture does. Kill/restart only that owned PostgreSQL lab. Never stop developer or
shared test databases, fill host storage, change networking, touch packet/capture
inputs, use provider keys or weaken the retained synthetic metadata boundaries.
Each owned lab/child is cleaned up by the existing fixture. Developer services,
schema0020, private files and original stash must remain preserved.

Run the complete eight-case owned native database-recovery file and relevant
shared process/forwarder checks, Ruff/format/typing and changed-content secret and
handoff checks. Record actual monotonic duration/probe counts and terminal results;
no finite test establishes arbitrary outage endurance, production SLA, RPO/RTO,
physical durability or independent release. Update state/risk/traceability and
commit the checkpoint only after its actual scoped gates pass. All other retained
MG-099/resource/disk/native/live, runtime/SBOM, provider/capture and release work
remains required.


## Actual progress

Only the existing database-recovery test changes: add brief/prolonged parameters
and bounded real health/auth/cookie/log probes before the existing restart. Full
Ruff/format checks pass and exactly eight cases collect. Driver6284 now runs that
complete file through actual owned Docker PostgreSQL and installed processes;
checkpoint101-native.log/json/xml retain results. Source ledger checkpoint101-
source.json binds406 files; no production/app/schema/pin change is introduced.
No checkpoint101 test acceptance is inferred from collection or the older runs.


A separate collection-only check finds and corrects the stale test-strategy
claim that capacity selects only two tests. The existing marker actually selects
two throughput and two real ENOSPC cases; the unchanged guarded image also runs
fixture catalogue checks. Actual collection reports4/1440, with1436 deselected;
this is inventory evidence, not a new functional or capacity execution. Preserve
the required four-case profile, original thresholds and bounded /spool mount.


## Actual acceptance and limits

All eight native cases pass in1911.90s pytest/1916.93s driver, with standard JUnit
8 tests/zero failures/errors/skips. Four original brief cases remain alongside
four prolonged cases; the actual observations are94.40,94.37,94.36 and94.34 real
monotonic seconds, nine liveness/readiness/auth/cookie/log probes each. Both
NET-001 and NET-003 pass under both admission interruption modes. Existing
installed API/worker/forwarder helpers exercise the complete original recovery,
lease, replay, evidence, human disposition, foreign-tenant and audit assertions;
shared helpers and all production code remain unchanged. No code correction is
needed after these observed E2E results.

Full Ruff check passes0.24s; format check passes424 files/0.33s. Eight scoped cases
collect; separate capacity inventory collects4/1440 with1436 deselected in2.86s
(5.20s driver). This corrects the stale two-capacity-case documentation, without
running load or changing CI, /spool, assertions, budgets or thresholds. No new
complete1436-case functional, Linux capacity, browser, production type/build,
dependency/image or remote CI result is claimed for this test/documentation-only
increment. Product source remains the accepted checkpoint100 implementation.

The terminal driver6284 result is checkpoint101-native.json/log/xml; source ledger
checkpoint101-source.json binds406 unchanged-during-run files. Standard JUnit and
all four duration/probe observations are validated. Every owned recovery container
and volume is removed; all13 developer tool/API/schema/web readiness checks pass
in2.26s. Developer/shared DBs, schema0020, services, private3 files and original
stash are preserved. No migration/reset/reseed, provider/credential/egress use,
capture, active runtime change, unrelated application action, push or deployment.
Final changed-content/handoff and scanned-byte staging checks precede the requested
local checkpoint commit.

A finite94-second experiment does not establish arbitrary outage endurance,
physical storage durability, production SLA, RPO/RTO or the cause of earlier
browser/socket events. Keep broader MG-099/093/031/035/037 database-disk/host-
resource/native/live and all runtime/SBOM/retention/provider/capture/remote/fresh-
machine/independent release gates. The full goal and continuation remain active.
Next independent application work is MG-070's bounded local evidence bundle and
citation contract under ADR-0005/0008, with external AI still disabled and no key
use. Read the AI/feature-plan skills and specification before implementation.


Final changed-content scan passes all12 checkpoint files with zero findings in
2.61s. Handoff verifies675 inventory paths,490 document links, eight unchanged
runtime/fixture/CI/lock inputs, three patch hashes,406 frozen sources, three
private files and original stash. The final documentation delta receives its
own scan before scanned-index byte comparison and the local checkpoint commit.
