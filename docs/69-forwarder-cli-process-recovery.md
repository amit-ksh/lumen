# Forwarder CLI process recovery

Status: scoped acceptance passed after checkpoint68 a840e9a.
Issues: MG-031/033/035/037/090/091/093; FR-004/005/006, NFR-001/003/004.
ADRs0009/0010/0019/0022/0024 and AGENTS.md boundaries remain authoritative.

## Scope and acceptance

Inspect current CLI/transport/store/private-file/locking behavior, API sensor
function-scope commit, reviewed fixtures and real TCP/worker tests. The CLI fixes
loopback port8000, occupied by the preserved developer app. Actual module launch
with --api-port reproduces safe invalid_arguments/exit2 before credential access.
Add only bounded integer --api-port (1..65535, default8000); host stays127.0.0.1.
No remote origin, credential argument, arbitrary input, capture or provider option.
Existing workspace/private delivery/catalogue/checkpoint rules remain unchanged.

Reach: installed CLI, argument negatives, actual loopback TCP fixture and a new
process-crash regression; docs/runbook/scenario/traceability/state. No API/schema/
migration/dependency/rule/UI change. Reuse existing private-file and test schema
ownership helpers. Each normal/failures journey owns a temporary minimal workspace
and random PostgreSQL schema, synthetic sensor bundle and exact Popen handles.
Do not read/change developer credentials or stop developer services.

After ingestion commits, the test TCP middleware holds its acknowledgement.
Require durable pending batch/zero checkpoint prefix, actual committed original
event IDs/batch key and no completion. A competing CLI must fail while the owner
holds its OS lock. Kill only that owned CLI process tree (including the Windows
venv redirector child), then release the held response. Fresh installed CLI must
recover the exact batch, finalize once, preserve original events and exact normal/
NET-003 outcomes. Another process restart and fresh-UID owned file rotation must
preserve events/evaluations/matches/alerts/incidents/completion/fingerprints/audit
and leave the foreign tenant empty. A changed port must fail against the stored
origin before any socket connection,
verified with a second owned listening socket. Output must contain no bearer or
raw metadata.

Run all current TCP cases and forwarder/reader/store/transport/related regressions,
static/contract/secret/build gates as applicable. Record actual failures/results.
Existing full1130 functional/19 capacity/172 browser results stay historical;
this increment cannot claim a new full gate from focused cases. Separate API/
worker process crash, native/live/image/release/P1/P2 gates remain open.

## Actual results

CLI limitation reproduction exits2 with fixed invalid_arguments, no request.
New invalid port/transport suite:32 passed0.65s. Initial long-line findings are
formatted; current touched Ruff check passes. Initial process driver84572
terminal0:2 passed,7 deselected in212.32s (3m32s).
Both normal/failures journeys pass. Add the new port's persisted-origin negative:
second owned listening socket must see no connection; no production change after
initial pass. Both complete relevant gates below include this addition.
Static/build46835 terminal0:lint/format220,mypy126, forwarder sdist/wheel and current
OpenAPI/browser61 pass. Actual ZIP entrypoint bytes match source/private config
absent; cli-process-wheel-proof.json. This is not a new full application gate.

Complete relevant Windows driver91636 terminal0: **71 passed in 917.80s
(15m17s)**, no failures/skips. All nine actual TCP cases, including both final
persisted-origin negatives, pass with the current source. Artifact:
cli-process-regression.log. Breakdown:45 reader/store/transport,14 prior
Forwarder,nine TCP,two app-scenario and one safe-diagnostic case.

The same71 cases pass in the rebuilt pinned Linux profile: **71 passed in87.41s
(1m27s)**, driver66355 terminal0. Image:
sha256:86d2ead56d848dee8408fb244c7df834b47bde2c2407ef0523b1f738d208aec1.
Actual image bytes for the changed entrypoint/unit/TCP files match host hashes
before pytest starts. Nonroot, read-only, capability-free, no-new-privileges,
private bounded /tmp and existing healthy test-DB network namespace; no host
mounts, Docker socket, developer credential or provider environment. Test DB
credential is forwarded by environment name only. Owned container exits0/is
removed; existing DB services/storage remain. Artifacts:cli-process-linux-build.log,
cli-process-linux-regression.log and cli-process-linux-container.json. This is
local Linux-container execution, not remote CI or a new full application gate.

Current collection:1136 functional plus2 separately required capacity cases out
of1138; cli-process-collection.log. Last complete1130 functional/19 capacity/172
browser results precede these six additions and remain historical. API/schema/
rules/UI/dependencies unchanged, so the complete backend/browser/web build,
capacity profile and locked dependency audits are not repeated here.

Final source scan52390 terminal0:539 text files,zero findings;
cli-process-final-source-secrets.log. Native doctor passes all13 toolchain/API/schema/
web checks; cli-process-doctor.log. Nine runbook PowerShell blocks parse.
Staged whitespace/private-ignore checks and generated545-path inventory pass.
No production/test change follows the relevant Windows/Linux gate launches.

Reproduce the relevant test selection in a separate terminal after test-DB setup:

```powershell
$env:APP_ENV='test'
$env:AI_ENABLED='false'
$cases=@(
 'apps/forwarder/tests',
 'tests/integration/test_forwarder.py',
 'tests/integration/test_forwarder_tcp.py',
 'tests/integration/test_app_scenarios.py',
 'tests/integration/test_safe_test_diagnostics.py'
)
.venv/Scripts/python.exe -m pytest @cases --require-postgres -q
```

Next: MG-031/033/037/091 API/worker OS-process crash/recovery and remaining
native/scenario lifecycle; MG-107/064 image remediation and every retained
release/P1/P2 feature. R-007 stays open for the remaining system-level evidence.
No capture, payload, AI-provider, production or regulatory gate is waived.
