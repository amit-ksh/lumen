# Loopback TCP fixture-forwarder scenarios

Status: locally verified checkpoint66, based on checkpoint65 commit37c8d12.
Issues: MG-031/033/035/037/091/093; SCN-001/002/003/004/006/007.

## Increment and acceptance

Close the actual network transport gap between the existing reviewed Forwarder,
Uvicorn API, isolated PostgreSQL and the supported continuous worker. Existing
forwarder integration uses an httpx in-process bridge; capacity uses ASGI HTTP
and real spawned workers. Preserve those failure/correctness gates.

Use only reviewed normal/new-peer/new-port/failures/unknown-origin metadata,
original frozen fixture clock and a high static mapping/global TCP443 baseline.
Expected events are1/1/1/6/1; exact positive matches are none/NET-001 one/
NET-002 one/NET-003 two/none respectively. Bind one reserved loopback socket on
an OS-assigned port; never use the existing developer API/database/schema or
external network. Reuse the existing random-schema fixture and installed server.
No dependency, runtime configuration, endpoint, rule, fixture or schema change.

Run actual Forwarder registration, heartbeat, durable checkpoint, file reads,
HTTP receipts and source completion. The ordinary continuous worker must drain
all event tasks and receipt-bound finalization. Verify exact committed evidence,
original historical policy and unknown identity, then restart the Forwarder and
rotate its file to fresh-UID copies. Require original source/event/evaluation/
match/group/completion identities and fingerprints, no duplicate consequences,
valid tenant audit chains and an empty foreign tenant. Read the resulting
metadata/evidence over actual authenticated TCP; missing authority stays denied.
Always stop only owned worker/server threads and close the reserved socket
before the random test schema is removed. No real capture/payload or clinical
behavior is exercised. Functional proof has no timing/SLA claim.

Relevant ADRs:0009 ingestion/evaluation,0010 strict metadata,0011 topology,
0021 source receipts,0024 committed leases/tasks,0025 finalization and0036 locks.
Run focused real PostgreSQL/TCP cases, forwarder regressions, touched formatting/
lint, source secret scan and staged review. Reuse checkpoint65 full functional/
browser/build evidence only for unchanged production code; do not claim the new
cases were part of that preceding run. Update state, scenarios and traceability,
generate inventory and commit the completed increment.

Native Zeek/capture, SYS-001 clock transitions, SCN-009 approval/SCN-010 invalid
input across the complete runner, release image/SBOM, managed recovery, remote
CI and all retained P1/P2/external gates remain required.

## Initial actual gate

First real TCP normal case fails only the new test's response-shape assumption:
47.02s, artifact forwarder-tcp-initial.log. Forwarding, heartbeat, source receipt,
worker drain/finalization, restart, UID rotation and identity snapshots pass;
event list intentionally omits service. The corrected test reads actual detail
for service and uses the existing unknown identity enum. No production contract
or behavior is changed. Full five-case rerun remains required.

Corrected run94292:1 passed/1 failed71.41s. The normal TCP lifecycle passes;
the positive case exposes another test assumption: AlertMatch has a composite
primary key, not id. Use SQLAlchemy's actual mapped identity for every snapshot,
retaining exact match membership. No model change or weakened assertion.

## Current complete TCP result

Driver73292 terminal0: **5 passed in229.08s (3m49s)**, no skips/failures.
Command: python -m pytest tests/integration/test_forwarder_tcp.py
--require-postgres -q -x. Artifact: forwarder-tcp-identity-corrected.log. Each
case uses a distinct owned random PostgreSQL schema, loopback socket and server/
continuous-worker threads. All exact original record/evaluation/match/group/
receipt identities and fingerprints survive fresh-UID file rotation and a new
Forwarder instance reading its persisted checkpoint. All source clocks finalize
against the original receipt; both audit chains verify and foreign data stays
empty. Actual analyst login/list/detail/evidence and anonymous denial pass.
Owned thread shutdown assertions pass before existing schema cleanup.

Repository Python lint/format220 files and strict mypy126 sources pass.
Collection:1127 functional cases plus two separately required capacity cases out
of1129. No new case is silently excluded from the functional/CI gate. Existing
forwarder/app-scenario regressions pass57 cases in292.59s (4m52s), driver69715
terminal0; forwarder-tcp-existing-regressions.log. Final standard source/staged
secret scan passes530 text files/zero findings, driver86450 terminal0;
forwarder-tcp-final-secrets.log. The prior1122
complete functional/172 browser/capacity/build proof belongs to unchanged
checkpoint65 production source, not a claimed combined1127-case rerun.

The durable restart here recreates a Forwarder instance against its actual file
checkpoint. Uvicorn and the continuous worker are owned test threads. Separate
OS-process restart/crash and CLI deployment remain their own evidence gates.

## Final checkpoint review and next work

Inspected API factory/lifespan/auth/event/investigation contracts; tenant fixture
ownership/migrations; reviewed catalogue/source bytes; Forwarder registration,
reader/checkpoint/transport/retry/completion; continuous worker and existing
forwarder/scenario/browser harnesses; ADRs0009/0010/0011/0021/0024/0025/0036.
No production/configuration, migration, dependency, provider or fixture edit.

Touched scope: one real TCP test module, this evidence record, scenario catalogue,
strategy, roadmap/backlog/sprint references, traceability and state. CONTENTS.txt
is generated from536 indexed paths; staged whitespace/private-ignore and diff
review pass. Full browser/build/dependency scans are not repeated for this test/
documentation-only increment; checkpoint65's unchanged-source results and open
image scan findings remain explicit. No stronger native/production assurance is
inferred. Commit after these actual gates; no push/deployment.

Next ready: MG-031/033/037 combined SYS-001/approval/invalid-input runner and
separate-process/CLI lifecycle evidence; MG-060/064/065/107 image/SBOM/release
work within existing metadata authorization. Managed recovery MG-067/103 and all
retained P1/P2/external gates remain. External AI stays hard-off; no credential
from cable/another repository/global source is read or used.

Post-test native doctor: all13 checks pass; forwarder-tcp-final-doctor.log.
