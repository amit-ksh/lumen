# 09 â€” Synthetic Simulator and Demo Scenarios

## Safety boundary

Simulator creates benign, fictional network behaviour to exercise ingestion/detection. It is not a medical device emulator and does not model treatment, alarms, patient data, clinical safety or firmware. Use fictional names, reserved documentation IP ranges and `.test`/`.invalid` hostnames.

## Device profiles

| Profile | Fictional device | Expected peers | Notes |
|---|---|---|---|
| DEV-PM-01 | Patient Monitor Demo | lab time server, demo telemetry collector | No patient telemetry |
| DEV-IP-01 | Infusion Pump Demo | lab management service | No infusion/control simulation |
| DEV-VENT-01 | Ventilator Demo | lab time server, demo telemetry collector | No clinical simulation |

## Scenario catalogue

| Scenario | Traffic pattern | Expected result |
|---|---|---|
| SCN-001 Normal baseline | Approved peer and port | No network anomaly |
| SCN-002 New peer | Device contacts unapproved lab IP | NET-001 |
| SCN-003 Unexpected service | Approved peer, unexpected port | NET-002 |
| SCN-004 Repeated failures | Several failed connections to responder | NET-003 |
| SCN-005 Sensor gap | Heartbeat stops past threshold | SYS-001 and stale sensor state |
| SCN-006 Unknown identity | Unmapped origin IP | Store unresolved; no confident device alert |
| SCN-007 Duplicate replay | Replay records twice | No duplicate events/alerts/incidents |
| SCN-008 Clock skew | Source time outside tolerance | Preserve times; mark skew |
| SCN-009 Baseline change | Admin approves previously unapproved peer | Future match no longer triggers NET-001; audit change |
| SCN-010 Invalid input | Malformed/oversized Zeek JSON | Safe rejection/dead-letter; worker continues |
| SCN-011 Approved connection volume | Both recorded directional counters sum above the original approved limit | NET-004; equality, zero, missing counters and unknown identity preserve their precise non-positive outcomes |

## Connection-volume capacity workload

[Checkpoint174](174-connection-volume-capacity.md) adds a separate 1,000-record reviewed synthetic workload for repeated fourth-rule capacity qualification. At an original 500-byte approval, its 200 NET-004 positives include exact totals above signed 64-bit range; equality, recorded zero and missing counters have explicit non-positive outcomes. It preserves the legacy workload's times and peer/port pattern, and must pass the existing four-worker throughput/latency, replay, finalization and audit gates. See the checkpoint for actual measured status; adding this fixture alone is not a performance pass.

## Original connection-volume evidence

[Checkpoint168](168-original-volume-evidence-dashboard.md) adds the opt-in `--volume-scenarios` application lab for SCN-011 and duplicate replay. Its seven reviewed volume records include zero, just below/equal/above 500 bytes, a missing counter, the exact sum of two signed 64-bit maximum counters and an unknown origin. Six configured events create two positive matches in one NET-004 alert. A later approval preserves original evidence, viewers retain the existing counter boundary, and inconsistent responses require explicit fresh reads. These are hand-authored fictional metadata, not generated device traffic or measured throughput. The ordinary forwarder and physical recovery acceptance remain open.

## Combined approval, invalid-input and visibility journey

[Checkpoint68](68-combined-tcp-scenarios.md) adds a reviewed two-observation
baseline-change input and actual combined TCP cases for SCN-005/007/009/010.
Both malformed/oversized focused journeys pass: ordinary admin approval selects
a new revision only for the later event; rejected metadata cannot complete a
source, repaired/fresh-UID rotation preserves old evidence; exact180s/+1us gap
and heartbeat recovery preserve authenticated human under-review disposition.
Source/package/wheel bytes match. Complete functional1130 cases, separate19-case
capacity and owned native reload/preservation pass in the checkpoint/state.
OS-process/CLI/crash lifecycle and release remain open. No deployed/live capture
or new payload class is exercised.

## Installed API and worker process lifecycle

[Checkpoint71](71-inflight-api-recovery-and-local-handoff.md) extends the same
SCN-002/004/007 installed journeys with an API crash during observed uncommitted
receipt insertion. No partial event, receipt, job, source clock or audit advance
survives. Ordinary CLI retry retains its original pending batch identity, then
the original lease/evidence/human/tenant assertions continue. Final Linux passes
75 relevant cases; native acceptance combines 11 initial and two corrected CLI
passes. This does not qualify database restart/loss, live capture or release.

[Checkpoint70](70-api-worker-process-recovery.md) adds SCN-002/004/007 journeys
with the actual installed API, worker and CLI as separate OS processes. An API
restart preserves committed admission facts and the real user session. A worker
crash leaves its committed lease intact; a replacement must respect the actual
unexpired fence, recover after expiry and finalize the original source once.
Human under-review disposition, original evidence, replay and tenant isolation
must survive further service restarts. Scope/results and remaining native/image/
release acceptance are recorded in the checkpoint/state ledger.

## Installed CLI process lifecycle

[Checkpoint69](69-forwarder-cli-process-recovery.md) exercises normal and repeated-
failure inputs through the installed module as actual OS processes. A held TCP
acknowledgement after database commit permits an owned client process-tree crash;
restart must reuse the durable pending batch and original completion/evidence.
It also checks competing-owner rejection, fresh-UID rotation and checkpoint origin
binding on a changed local port. API/worker still run as owned test threads in
this fixture. Actual results and remaining native/release gates are in state.

## Loopback transport acceptance

[Checkpoint66](66-loopback-forwarder-scenarios.md) adds actual reserved-loopback
TCP through the installed Uvicorn/API, PostgreSQL and ordinary continuous worker
for SCN-001/002/003/004/006/007. Five reviewed fixtures retain exact positive/
negative expectations, receipt finalization, durable Forwarder instance restart,
fresh-UID file rotation, authenticated metadata/evidence and foreign-tenant
checks. Actual command/results are in the checkpoint/state ledger. API/worker
run as owned test threads, not separate deployment processes. This is reviewed
fixture HTTP transport, not native Zeek, captured packets or clinical behavior.
Checkpoint68 adds combined SYS-001/approval/invalid-input journeys above. Native
capture, OS-process/CLI/crash lifecycle, release and full-scope gates remain.

## Reproducibility

Each scenario needs stable ID, input fixture, expected event count, expected alerts/non-alerts and cleanup. No external networks or real captures. Review generated fixtures before committing.

Nine reviewed metadata inputs now cover normal/new-peer/new-port/failure/unknown
and replay/time boundary cases in the real ingestion/worker regression under
[checkpoint 46](46-net003-event-time-windows.md). Their exact configuration,
record/group/match counts and near misses are in the
[fixture profile](../data/fixtures/metadata-v1/README.md). Source/package copies are
byte-verified; they are hand-authored metadata, not native Zeek/captured traffic.
Native forwarding of the failure fixture produces actual NET-003 evidence and
idempotent repeat. SCN-005 SYS timers, full SCN-009/010 workflow/runner, native/live,
complete scenarios and measured 1,000-event/release acceptance remain required.

The [initial seed](36-demo-seed.md) now provides these three profiles/mappings with stable IDs, users and fixture sensor. It creates no scenario traffic, heartbeat or alert. Configuration epoch covers the supplied metadata fixtures; future baseline phases/runner clocks must remain explicit. Scenario catalogue acceptance still requires actual ingestion/rule/worker implementation and replay evidence.

## Demo script

The additive `metadata-v1-peer-edges` read-boundary fixture has five original
records/four endpoint groups, reserved IPv4/IPv6 responders, TCP/UDP, port 0 and
65535, and a repeated endpoint. Its explicit configuration/expected predicates
are in the [reviewed catalogue](../data/fixtures/metadata-v1/README.md). It supports
SCN-002/003/007/008 and MG-050/051/053; no native traffic or new data class is added.

1. Show synthetic/non-clinical banner and capture scope.
2. Show three fictional devices and static mappings.
3. Run normal baseline; show no anomaly.
4. Run new-peer, unexpected-port and repeated-failure cases; inspect evidence.
5. Stop heartbeat; show SYS-001 and explain it is lost visibility, not compromise.
6. Add note and update incident status.
7. Replay same data to demonstrate idempotency.
8. Explain limitations: capture-point visibility, no process insight, no control, synthetic data only.

[Checkpoint170](170-volume-forwarder-acceptance.md) verifies SCN-011 through ordinary TCP and the real CLI, including post-commit response loss, restart and fresh-UID rotation. The seven records produce 27 event evaluations and exactly two NET-004 matches; original counters and policy references remain exact.
