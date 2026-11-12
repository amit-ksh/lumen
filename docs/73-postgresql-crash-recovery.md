# PostgreSQL crash recovery for the installed synthetic pipeline

Status: scoped native crash/recovery acceptance verified after6c3d872.
Issues MG-031/033/037/093/099,
FR-004/005/006/014/016/018/019 and R-007/022/027. Preserve
[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md),
[process recovery](71-inflight-api-recovery-and-local-handoff.md) and the full
[roadmap](28-implementation-roadmap.md). No release or complete-sprint claim.

## Planned increment and acceptance

Reuse the existing installed API/worker/forwarder NET-001/NET-003 journeys,
including the observed uncommitted API rollback, original pending-batch retry,
actual worker lease expiry, deterministic evidence and human investigation state.
Add a real PostgreSQL crash after committed evidence/human state exists. Use a
new labelled disposable PostgreSQL container and labelled persistent volume,
fresh synthetic credential, pinned existing image and allocated loopback port.
Never stop/reset/recreate the developer or shared test database. No host secrets,
capture/payloads, provider calls or Docker socket enter an app/test container.

During database loss, the same installed API process must keep liveness while
readiness and authenticated reads/writes return safe503 responses. Existing user
cookie authority must not be cleared. The same continuous worker must survive,
report bounded unavailability and reconnect without manual restart. Restart the
exact owned PostgreSQL container with its original volume; do not migrate/reseed
or replace credentials. Verify durable facts, audit chains, original session,
human status/version, actual forwarder replay, evidence and foreign-tenant denials.
Retain cleanup and log-redaction assertions. Verify labels before fault/cleanup.

Run the two new native journeys and relevant existing process/forwarder/worker
regressions, static checks and source scan. Record failures and actual results.
Separate Linux/native/live/whole-suite/capacity/release and all retained P1/P2
gates remain required. No production configuration/schema/rule/API change is
planned unless the end-to-end experiment reproduces a real defect.

## Initial native observation

First run55596 exits1: one case fails in71.02s before reaching the new database
fault. The existing taskkill tree operation times out at its10s bound twice
during owned API interruption/cleanup. Disposable PostgreSQL container/volume
are removed. Verify the orphaned API20172 and children by executable, creation
time and expected uvicorn arguments; a normal taskkill retry terminates that
exact tree, exit0 in3.29s. Do not touch developer processes or treat this as a
database-recovery pass. Retain log/proof database-crash-native-e3f901e5bb434d8691135fbf67aee6d3.
The cause of this native cleanup delay is unconfirmed; repeat the unchanged
journey before changing a timeout or production behavior.

Full Python lint/format passes224 files; strict typing passes127 sources.
Twelve existing process cleanup/profile/secret-filter unit cases pass0.64s.
All four old/new process journeys collect. These are scoped checks, not full
backend/browser/capacity/release acceptance.

Unchanged retry28205 reaches the database fault but fails readiness recovery;
the independent schema observer also cannot reconnect. A separate owned fixture
experiment confirms the cause: Docker's empty HostPort allocation changes from
59111 to60159 after restart of the exact same container. The API still targets
its original endpoint. No application-pool defect is established by that setup.
Retain the failed native233.04s driver proof. The diagnostic's original red
snapshot is shown in tool output (same container480beb34,59111 to60159); its fixed
JSON filename is subsequently reused by the green diagnostic. Do not present
that current JSON as the initial failure artifact.
An initial one-off runner omitted the pytest options plugin and ran no tests;
the corrected reproduction fails as expected in12.73s.

Fix only the disposable lab: select an available loopback port and explicitly
publish that number, then assert both configured and actual binding identities
before/after every running-state inspection. Port contention fails setup safely;
no unrelated listener is stopped. Keep all production connection/retry policies
and native taskkill bounds unchanged. Re-run the minimal reproduction and both
complete native journeys before accepting this correction.

Corrected endpoint reproduction62448 passes in10.43s: same container b5f3562e,
configured/published port64261 before and after the actual crash. The current
database-port-reproduction.json records this green run. Initial failures remain
recorded above; no application-pool fix or full recovery pass is inferred.

Native69977 passes NET-001 but NET-003 again times out in taskkill at10s before
the database fault:1 pass/1 failure in385.82s. This reproduces the administrative
utility deadline issue across both API and worker interruption. Raise only that
test cleanup command allowance to30s. Still require successful tree termination
or an observed concurrent exit, then wait for the actual owned process to exit.
The production30s lease, before-expiry fence, retry/detection policies and all
database-outage assertions remain unchanged. Re-run both final-source journeys.
Earlier Linux75 passes cover the prior helper; do not relabel them as a final
helper-byte run. Initial source scan15119 passes551 text files/zero findings;
the one-line helper correction requires a final scan.

## Final observed acceptance

Native10727 exits0:both NET-001/NET-003 journeys pass in387.53s. Proof and log:
database-crash-native-3ab03921e53f44348e43dd83f51babf4. All three source hashes are
unchanged throughout the run. Actual PG kill exits137; the same owned container,
volume, explicit host endpoint and credential restart without migration/reseed.
The same API/worker processes survive: liveness200, readiness/auth read/write503
during outage, no cookie removal, bounded worker-unavailable reporting, automatic
pool/worker recovery. Original event/admission/completion/evaluation identities,
audit validity, human status/version and original user session survive. Actual
CLI replay preserves results; foreign-tenant reads/mutation remain denied.
Owned child processes, databases and persistent volumes are removed.

Final-source Linux48446 exits0:75 relevant existing process/forwarder/scenario/
cleanup cases pass in238.67s. Image
sha256:2ed565bf952825af65db97e8c1731fc5ae7dca0596f1a5d6d03b319ab7aff4ff.
Four source hashes are checked inside the nonroot/read-only/capability-free
container before execution; owned runner removed. This covers the shared
journey/refactored helper, not the new Docker-controlled crash cases on Linux.
Earlier75-pass run250.32s remains historical and uses the earlier helper bytes.

Final full Ruff lint/format passes224 files; strict typing passes127 sources.
Initial12 helper/profile/filter units pass0.64s; final two Windows cleanup
positive/negative units pass0.04s. Collection1156 functional plus2 separate
capacity cases is not a new complete backend execution. Final source scan24285
exits0:551 text files, zero findings, durable database-crash-corrected-source-scan
log/json. All13 doctor/toolchain/API/readiness/web checks pass. Existing developer
and shared test database identities/pins stay unchanged; no reset/reseed occurs.

## Remaining work

MG-099 remains open for database interruption during uncommitted work, longer
outage/disk/resource-failure paths and the remaining native/live lifecycle.
No new complete backend/browser/build/capacity/locked-dependency audit or remote
CI result is claimed. Image security/full SBOM/recipe, independent/managed
recovery/release and all retained P1/P2 features remain required. External AI
stays disabled, including the reserved repository-specific Gemini credential.
