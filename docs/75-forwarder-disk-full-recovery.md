# Forwarder recovery after real spool exhaustion

Status: scoped real ENOSPC and CLI recovery acceptance verified after4c4b8c8.
Issues MG-031/035/037/093/099,
FR-004/005/006/014/016/019 and R-007/022/027. Preserve
[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md),
[TCP CLI recovery](69-forwarder-cli-process-recovery.md),
[resource profile](65-synthetic-pipeline-capacity.md) and the full
[roadmap](28-implementation-roadmap.md). No release or complete-sprint claim.

## Planned increment and safety boundary

Reuse the real loopback API/PostgreSQL/continuous-worker/installed-CLI journey.
Hold the actual ingestion ACK after the server commits; keep an original pending
batch in the client spool. Exhaust only a new4MiB nonroot private tmpfs inside
an owned read-only/capability-free Linux test container. Check the fixed mount,
filesystem type, bounded capacity and private owner/mode before any fill. Never
fill a host path, developer volume, pytest temporary filesystem or real capture.
Keep process logs outside the full spool, matching normal separate stdout.

Release the real ACK into the full spool. Require actual CLI safe non-success,
unchanged original pending checkpoint and no leaked atomic temporary file.
Free only the owned filler, restart the actual CLI and verify exact batch/event
identity, complete rule/evidence results, no duplicate replay, owner exclusion,
origin binding, fresh-UID rotation, tenant isolation and valid audit. Cover
NET-001 and NET-003; no mocked write/fsync/errno, fake clock or weakened bounds.

Use the existing required isolated resource-profile gate. Keep its two original
1000-record throughput/latency cases and targets unchanged; add the two storage
cases after them, with the bounded /spool mount supplied explicitly in CI/runbook.
The capacity marker now denotes this Linux resource profile; ordinary functional
selection still excludes it and cannot stand in for either required gate.
No dependency/schema/production behavior change is planned unless the real
experiment exposes a defect. Preserve all product and external AI/capture gates.

## Actual isolated profile result

Driver4987 exits0;21 cases pass in129.17s:17 catalogue, two original1000-record
benchmarks and two real ENOSPC/CLI recovery cases. Image
sha256:ee7a9911ebb056563597d5a3ee0afe3dc1c2926a7ea548cde13b4795c5dd578b.
Proof/log prefix: forwarder-spool-resource-02d36a2ab25743e687f6955a1598e1c4.
Five source hashes are verified inside the nonroot/read-only/capability-free
runner before execution and remain unchanged during the run. The image's exact
CMD is checked against the Dockerfile; actual tests follow the same CI order.
Owned runner is removed. No provider key, Docker socket, host write mount or
developer database enters this runtime.

Original targets remain>=20 records/s and<=5s conservative post-commit bounds.
Run1:22.878 pipeline records/s, maximum3.160s; run2:22.713 records/s, maximum3.488s.
Both preserve exact1000/3000/200/two-alert/two-incident totals, replay/completion
and audit checks. No competing heavy test/scan is started during measurement.
This characterizes the same finite ready Linux ASGI/four-worker fixture profile,
not native TCP throughput, a capture rate or a production SLA.

Both storage cases reach kernel ENOSPC on the verified4MiB tmpfs and zero free
blocks. After real server commitment, release the real ACK; CLI exits1 with the
safe halt message, original pending checkpoint and no atomic temporary residue.
Free only the owned filler; actual CLI retry preserves the batch ID and original
event IDs, completes deterministic rules/evidence and retains exclusive-owner,
origin-switch rejection, fresh-UID rotation/replay, tenant and audit checks.
Spool directories/owned filler are removed. No injected OSError/write/fsync or
weakened production retry/lease policy is used. Application code is unchanged.

## Regressions and limits

Linux98683 exits0:75 existing process/forwarder/scenario/cleanup cases pass in
201.34s. Image
sha256:2de0cabecf50fb0110c0e5c3edea33dadacd6db1b1d53d1a7ac93618c22beeb1.
Four current source hashes are verified before execution and the owned runner
is removed. Native Windows44424 exits0:both unchanged CLI process/owner/origin/
rotation journeys pass203.52s. Its minimal driver records exit/duration; exact
source-byte bindings are supplied by the resource and Linux proofs, not an
additional native before/after-hash attestation.

Full Ruff lint/format passes225 files and strict typing passes127 sources.
Collection1158 functional plus four required resource-profile cases (two
performance/two storage) is not a full functional execution. Source scan38613
exits0:554 text files, zero findings, durable spool-source-scan.log/json.
The required CI profile and maintained Windows recipe supply the same bounded
mount. Remote CI execution remains unverified. Original capacity workload/
threshold source, application code, schema, contracts, fixtures and dependency
locks remain unchanged. No vulnerability finding or release gate is waived.

This verifies client-spool ENOSPC after server commitment on Linux tmpfs, not
host filesystem power-loss durability, database-disk exhaustion, quarantine/
backoff write failure or a production storage SLA. Longer outages and the
remaining resource/native/live/release paths stay MG-099 work. Full image/SBOM/
recipe, independent/managed recovery, optional AI and all retained P1/P2 remain.
No provider key is used; Gemini remains disabled. The full goal stays active.

Final handoff validates303 document links,560 inventory paths, seven unchanged
runtime/profile/fixture/lock files and exactly the intended CI/TOML/Dockerfile
changes. Initial direct Git-byte comparison sees unchanged Windows CRLF versus
Git LF in the benchmark file; use configured normalization without modifying
that file. Execution proofs retain actual raw-byte hashes. Twelve final edited
documents scan with zero findings; all13 doctor/service checks pass. The current
Windows recipe's embedded Python parses and all13 PowerShell examples across
README/environment/resource runbooks parse without execution. Direct artifact
invocation first fails to import the repository; a mistaken underscore module
name also fails. Running the existing audit through runpy from the repository
root passes. These launch errors do not rerun or invalidate the test evidence.
Staged checks pass: four execution-bound source/config hashes match the resource
proof; unchanged benchmark and runtime index bytes equal HEAD. Exactly18 intended
files are staged, with no credentials/artifacts and no whitespace errors.
