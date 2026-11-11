# API and worker process recovery

Status: scoped acceptance passed after checkpoint69 c7fb66c.
Issues: MG-031/033/035/037/091/093/094; FR-004/005/006/014/016/018/019.
[Requirements](02-requirements-and-acceptance.md), [historical ingestion](adr/ADR-0009-ingestion-and-evaluation-correctness.md),
[session topology](adr/ADR-0011-development-and-session-topology.md),
[durable rule work](adr/ADR-0024-durable-rule-tasks-and-network-matches.md),
[human workflow](adr/ADR-0029-human-investigation-workflow.md) and
[head locks](adr/ADR-0036-independent-worker-head-locks.md) apply, with the existing
0012/0019/0025 decisions and AGENTS.md.

## Scope and plan

Use installed Uvicorn/API, continuous worker and Forwarder module entry points as
separate owned OS processes, a random migrated test schema and loopback sockets.
Existing PostgreSQL connection options select the validated owned schema; no
production configuration or API/schema/rule/dependency/UI change is required.
Only explicit generated test settings/credentials enter child environments.
Never read developer credentials or provider keys. Preserve developer services,
DB volumes and the entire retained feature ledger.

Inspect startup/settings/health/session proof, shared workspace/private-file and
subprocess ownership, canonical fixture admission/completion, committed claims,
tenant head locking, expiry fencing, historical rules and human workflow.
Reuse the checkpoint69 workspace/process cleanup code in a small shared test
helper. Add positive NET-001/new-peer and temporal NET-003 process journeys.

Require real CLI admission/completion with original event/fingerprint/config/
receipt references. Kill/restart only the owned API, retaining the actual user
cookie and immutable admission facts. Hold the synthetic tenant audit head only
long enough to observe an independently committed worker lease and kill that
owned worker before consequences. Release the lock, start a fresh worker and
prove the unexpired original lease cannot be stolen or prematurely finalize the
source. Allow its actual30s lease to expire without modifying timestamps/state;
require exact retry2 and complete original rule/group/finalization/audit results.
Human under-review status, session authority and original evidence must survive
further API/worker restarts and CLI replay. Require actual role/tenant negatives,
secret-free logs and cleanup of every owned child before schema teardown.

Run the focused process journeys, all TCP/forwarder regressions and relevant
worker/session/workflow tests plus static/contract/secret checks. Verify both
native Windows and the existing pinned isolated Linux profile. Record actual
failures/results before commit. Prior full1130 functional/19 capacity/172 browser
evidence is not a new whole-application gate. Image/payload/live/remote CI,
managed recovery, release and all retained P1/P2 gates remain open.

## Actual initial results

Initial Windows process38635 terminal0:2 passed in213.73s (3m33s), both NET-001
and NET-003 journeys. API/session/admission preservation, committed killed lease,
unexpired replacement fence, real expiry/exact retry2, source finalization,
human status/second restart/replay, HTTP tenant negatives and secret-free logs
all pass; process-recovery-initial.log. No production change is needed.

Review of completion_ready_predicate confirms finalization gates NET-003, not
independent NET-001/002 completion. Make the test wait for every source dispatch/
rule task to finish before asserting all-rule totals, with no failed task. This
strengthens readiness; it does not alter production scheduling or assertions.
The final gate must include that observation correction. Static/collection2843
terminal0:lint/format222,strict mypy127 including the helper,OpenAPI/browser61
current;1138 functional/2 capacity out of1140 collected. Initial line lengths
are formatted without suppression. The completed final gates below include the
all-rule observation correction.

## Parallel read-only image research

While the complete functional gate runs, inspect three exact build-configuration
text files at upstream9.0.1 commit d6ac56c. The [configure wrapper](https://github.com/zeek/zeek/blob/d6ac56cdb31f3e643d88eb5c7421a31df7d3a520/configure)
maps --disable-javascript to DISABLE_JAVASCRIPT; [CMake](https://github.com/zeek/zeek/blob/d6ac56cdb31f3e643d88eb5c7421a31df7d3a520/CMakeLists.txt)
conditionally skips Node discovery/plugin inclusion. Auxiliary/test installation
switches also exist. This supports investigating a separate minimal candidate;
it does not prove link-dependency removal, parity or a passed security gate.

Public tag/tree metadata pins24 submodules and15921 entries, including846 named
capture paths. No capture contents, archives or source checkout are requested.
Git's metadata-only capability check advertises filtering, with credential
helpers disabled; no clone/fetch occurs. Only the three explicit configuration
text files are retrieved. Ignored artifacts/zeek-minimal-build-research contains
hash-bound text proofs/tree metadata, not packet inputs. Runtime/fixture/CI pins
stay unchanged; source acquisition must continue to exclude upstream test data.

## Complete Windows functional gate

Driver67611 terminal0: **1138 passed,2 capacity deselected in2686.39s (44m46s)**,
no failures or skips. process-recovery-full-functional.log includes the final
all-rule observation correction, all11 TCP/process cases and every current
backend test. The two capacity cases retain their separately required profile.
All production/test sources stay frozen after this full-suite launch.

Initial Linux driver96541 exits1 during image build: Docker engine pipe is
unavailable, before any tests/container launch. Preserve process-recovery-linux-
build.log and process-recovery-linux-attempt1.json. Resumed inspection finds
Docker/native API/worker/web stopped. Restore the same installed engine and
existing pinned containers; start the stopped disposable test DB. Developer DB
already resumes with its original volume. Read-only schema0018/51-table check
passes. Restore hidden API8072/worker21264/web13076 without reset, recreation,
seed, migration or credential change; endpoint/worker readiness passes. Proof:
process-recovery-services-2250421f9b33464093c78b87f0fbc0ba.json.

Retry61358 terminal0 after verified engine/PG readiness: **186 passed in406.08s
(6m46s)**, no failures/skips. The same frozen source covers forwarding/TCP/process,
worker lease/locking, auth/session/tenant boundaries and human workflow. Image:
sha256:73d3b6b97654a36a98346623e5584771c1fdca8ec8f8939cb335fdc9948b48f6.
Actual image bytes for the three changed Python files match the host hashes
before pytest. Nonroot/read-only/capability-free/no-new-privileges, bounded private
/tmp and the existing test DB network namespace; no host mount or Docker socket.
Only the repo test-DB credential is forwarded by environment name. Owned container
exits0/is removed. Separate process-recovery-linux-retry-build.log,
process-recovery-linux-retry-regression.log and process-recovery-linux-retry-container.json
bind the accepted attempt, without hiding the initial environment failure.

Final native doctor68314 terminal0 passes all13 checks after restoration;
process-recovery-final-doctor.log. Final source scan53717 terminal0 passes542 text files,zero findings;
process-recovery-final-source-secrets.log. All11 documented PowerShell blocks
parse, new setup/checkpoint links resolve, and the548-path generated inventory/
staged whitespace/private-ignore checks pass. Tested source bytes match the
current index and accepted Linux proof. Product source remains unchanged.
No production/test change follows the Windows/Linux gate launches.

The service recovery exposed contradictory legacy setup text: unimplemented
bootstrap/login claims, obsolete env names and a mandatory repository move.
Synchronize docs05 with ADR-0011 and the maintained docs29 runbook, preserving
all host/sensor/release commitments and their gates. No new bootstrap wrapper,
configuration variable or dependency is introduced.

Reproduce the complete functional gate after the runbook's separate test-DB setup:

```powershell
.venv/Scripts/python.exe scripts/mg.py test-db
```

The Linux186 selection comprises45 reader/store/transport,14 Forwarder,nine TCP,
two process-recovery,two app-scenario,one safe-diagnostic,38 worker,44 auth/session/
tenant-boundary and31 human-workflow cases. This is local container evidence,
not remote CI or a fresh-machine walkthrough. Prior19-case capacity/172-browser
and web production-build/locked dependency-audit evidence is retained, not rerun
for this test-only increment. Production API/contracts/rules/fixtures/dependencies
are unchanged; no generated contract or runtime pin is modified.

Registered fixture event time remains historical. Infrastructure lease/session
expiry uses the actual host UTC clock. API tests here stop after committed
admission; in-flight API/database outage and broader native sensor resilience
remain MG-099/031/033/037 work. MG-107/064 minimal-image remediation is next ready;
all release, managed recovery, independent review and retained P1/P2 gates remain.
