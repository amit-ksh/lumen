# Combined synthetic TCP scenario journey

Status: scoped acceptance passed, based on checkpoint67 commit908e25f.
Issues: MG-031/033/035/037/040/044/055/091/093; SCN-005/007/009/010.

## Scope, inspection and plan

Use existing actual loopback Uvicorn/Forwarder/continuous-worker fixture and owned
random PostgreSQL schema. Existing synthetic metadata inputs do not straddle an
ordinary non-backdated admin approval, so add one hand-reviewed two-row metadata
fixture and identical packaged copy, preserving every existing input and hash.
Touches: closed catalogue, its pins/byte checks, source/package fixture files,
profile readme, combined TCP regression, scenario/traceability/state references.
No new endpoint/schema/migration/dependency, capture, payload, clinical action or
provider behavior. Inspect AGENTS, roadmap/scenarios/detection, ADRs0009/0010/
0016/0026/0029/0036, source registration/forwarder reader/state/transport, current
HTTP baseline/workflow/sensor contracts and live services before implementation.

Reserved topology:192.0.2.11 ->198.51.100.21 TCP443/SF, zero application-byte
counters, no service. Hand-authored fixture mode, keys baseline-before/after,
source clock2026-11-05T12:00:00Z and12:00:01Z. Original high static mapping,
approved peer198.51.100.20/global TCP443 baseline. First event matches NET-001;
admin explicitly approves peer21 at12:00:00.500000Z; second event selects that
new immutable revision and has no network match. Keep exactly2 events,6 network
rule evaluations,1 network match/alert/incident and1 completion receipt.

Parameterize malformed and oversized metadata line2. Actual forwarder durably
quarantines only reason/hash/offset; never publishes completion or a false event
from rejected input. Repair by owned file rotation: same original source, duplicate
first event plus one accepted second, exact historical references and old alert
preserved. Repeat fresh-UID rotation with no new facts/consequences. Require
receipt-bound source finalization and tenant audit validity/empty foreign tenant.

Pulse the sensor at source clock12:00:01. At180s its HTTP health remains recent
and no gap exists; at+1us the existing worker creates exactly one SYS-001 episode,
alert and incident. An authenticated human marks that incident under review;
actual heartbeat recovery closes only the visibility interval and preserves
human disposition/version. Replay and audit must remain coherent. Do not move
the clock backwards or invent contact/device health.

Run new actual TCP cases, catalogue/source/forwarder/baseline/sensor/workflow
regressions and relevant static/build/contract/secret gates. Catalogue is additive;
verify packaged wheel bytes and full current backend gate. Rebuild/run the
separate capacity profile without concurrent heavy gates; keep its original
targets and source data. Record every actual failure/result before checkpoint
commit. Existing172-journey browser evidence is not a new UI/release claim.

Native packet/live/payload authorization, separate OS-process/CLI lifecycle,
remaining image vulnerabilities, remote CI/fresh-machine/independent assurance,
managed recovery and full retained P1/P2 requirements remain open.

## Actual acceptance results

Catalogue:17 passed in0.55s; source/package byte identities and exact12:00/12:01
clock/key/metadata properties pass. Focused TCP driver15743 terminal0:2 passed,
5 existing cases deselected in150.99s. Initial unused-variable/line-length lint
findings are corrected with an exact source-ID assertion and shorter rationale;
no suppression. The complete gate below includes both corrections.

Functional driver83603 terminal0: **1130 passed,2 capacity deselected in2353.28s
(39m13s)**. No skips or failures. This includes all seven real TCP cases and the
new catalogue check. Artifact: combined-tcp-full-functional.log. Production/
test/fixture sources stay unchanged from this gate through checkpoint review.

Static/build21843 terminal0: lint/format220, strict mypy126, current OpenAPI/
61-operation browser contract and contracts sdist/wheel pass. ZIP inspection
matches exact source/package fixture/manifest/catalogue bytes:12 descriptors,
2 new records, no private delivery/config files. combined-tcp-wheel-proof.json
binds the wheel/descriptor hashes. Final source scan77484 terminal0:538 text files,
zero findings; combined-tcp-final-source-secrets.log. Staged whitespace/private-
ignore and generated544-path inventory checks pass; eight runbook blocks parse.

Capacity driver12926 terminal0: **19 passed in106.67s**,17 catalogue and2 repeated
1000-record cases. Rebuilt source-only image:
sha256:7b39cf84a3df0439b1c52499d6a4a3eac43bd5e774a02015d4e21e952159c38d.
Original workload hash cce546b45e50a1c92a51b464d309f3c4232ca89fd509be3c2e2b26113b855060,
test source, four ready follow processes,1s poll,20-record batches and maximum
3 pending batches remain unchanged. No concurrent heavy gate. Exact original
event/evaluation/match/group/receipt, reverse fresh-UID replay and audit checks
pass. Owned container exits0 and is removed; existing test DB is preserved.

| Metric | Run1 | Run2 |
|---|---:|---:|
| Pipeline records/s (target >=20) |23.563|22.432|
| Active admission records/s |52.672|49.181|
| Conservative post-commit bound p50/p95 seconds |2.241/3.248|2.307/3.015|
| Maximum bound seconds (target <=5) |3.705|3.402|
| Four-process readiness seconds, excluded setup |4.529|4.575|

Artifacts: combined-tcp-capacity.log, combined-tcp-capacity-container.json and
combined-tcp-capacity-image-build.log. This retains the finite ready Linux
ASGI/PostgreSQL/four-worker qualification. It is not TCP/capture performance,
cold-start/saturation, remote hardware or a production SLA.

Native driver31156 terminal0: guarded reload of only the owned API/worker;
new launchers4160/27192, existing web24700 preserved. All51 table digests and514
actual rows match across startup/idle; private delivery bytes unchanged. Schema
0018_workspace_settings, both health endpoints, worker idle and one-transaction
empty poll pass. Only after the preservation snapshot, an authenticated sensor
catalogue read verifies12 inputs/new fixture2 records; web returns200. That read
can legitimately consume a rate budget, so later all-table equality is not claimed.
Proof: combined-tcp-native-db1b4b7cdc5c4f039d56688d935bbd16.json. No reset/reseed,
volume removal, web restart, provider/capture request or credential change.

The read-only ownership guard first reproduced CIM microsecond versus kernel
100ns precision and unnecessary regex escaping. Record each exact timestamp form
and compare like APIs, with literal web-command checks; no identity check is
waived. Final reload rechecks all four identities and open process handles before
stopping the exact owned applications. Console helpers/web are outside the set.

Final read-only doctor passes all13 toolchain/service checks;
combined-tcp-final-doctor.log.

No UI source changes: prior172-journey browser, web production-build and locked
dependency audit evidence is retained, not rerun here. Next: MG-031/033/037 OS-
process/CLI/native lifecycle, MG-107/064 image remediation, retained release/
P1/P2 commitments. Separate packet/payload/external enablement gates stay open.
