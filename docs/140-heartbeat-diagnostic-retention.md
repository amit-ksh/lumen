# Checkpoint 140 - Historical heartbeat diagnostic retention

[MG-066](22-issue-backlog.md), [FR-003, FR-013 and NFR-011](02-requirements-and-acceptance.md) and [ADR-0045](adr/ADR-0045-source-retention-state.md). Schema `0025_heartbeat_retention` adds a separate administrator policy and atomic cleanup receipt on the isolated candidate. The shared developer app stays on schema0024.

## What is eligible

An older heartbeat must be at or before the server-time cutoff. Its own visibility evaluation and its immediate successor's evaluation must have completed. Its timer must be done or superseded. The latest heartbeat always keeps its diagnostics. The basis and recovery for an existing SYS-001 episode, including an open interval's relevant receipts, keep their diagnostics. Authenticated contact and visibility consequence writers share the tenant writer lock used by approval, so the server can recheck a stable eligible set before clearing fields. Pending leases and failed evaluations cannot qualify.

The cleanup clears only the forwarder and Zeek versions, reported capture state, capture drops and backlog. A tenant-bound marker links the retained heartbeat to its receipt. The database requires the marker and cleared fields to agree. Receipt ID, key, canonical request digest, credential reference, sensor, sequence and server timestamps remain. The digest supports exact replay and different-body conflict without reconstructing the erased fields. Latest-sensor diagnostics and existing evidence links remain available. Archived copies follow separate custody and retention controls.

## Administrator API

- PATCH `/api/v1/retention-policy` with `heartbeat_diagnostics_days`, current version and rationale. A whole number from 1 to 3650 enables a period. Null disables it. Omission preserves that duration. Existing periods and installations start with the new class disabled.
- GET `/api/v1/retention-heartbeats` shows the current revision, server cutoff and bounded eligible count.
- POST `/api/v1/retention-heartbeat-runs` with a new operation reference and reviewed policy version. The server erases diagnostics for at most 100 eligible receipts. The row markers, operation receipt and audit commit together. An identical retry returns the same receipt. An operation reused with another version conflicts.
- GET `/api/v1/retention-heartbeat-runs/{run_id}` retrieves the original tenant-owned receipt. Other roles lack access.
- Downgrade reproduces the prior rows before any policy or erasure history. After such history exists, downgrade refuses. Existing version 3 recovery commands refuse any database with a heartbeat erasure receipt until exact marker and receipt verification is implemented.

## Verification

- All six targeted PostgreSQL cases passed in 26.35 seconds. They exercised authenticated contact, microsecond cutoff, rotated-token replay, conflicting replay, exact receipt read/replay, preservation of current and pinned diagnostics, pending successor work, authorization, tenant isolation, bounded batches, immediate audit and deferred commit failures, prior upgrade, model drift and guarded downgrade.
- Ruff, mypy across 171 files, all 344 client checks, web lint and the 85-operation generated contract check passed. The offline API wheel and source archive built.
- The initial broader PostgreSQL run passed 144 of 146 cases. Both failures were older-schema migration fixtures. An ORM insert tried to set the new marker before the column existed. Using the database's implicit null avoided writing or fetching that column when creating a heartbeat. The focused rerun passed both historical migrations and the schema0025 round trip in 8.72 seconds.
- The final 12 browser retention cases passed on desktop and mobile in 1.2 minutes. The isolated runner removed its owned resources. The existing web app built with pinned Node 24.22.2.
- All 24 portable-record and recovery CLI tests passed. The API build was repeated after the mapper correction, and the wheel contained the final checked source.
- The shared developer API and dashboard both returned HTTP 200 on schema0024.
- The final seven focused cases passed in 28.01 seconds. The added concurrent approval case verified that two simultaneous requests returned the same receipt and produced one marker and one audit event.
- The corrected full PostgreSQL rerun passed all 146 cases in 318.87 seconds.
## Next

MG-066 exact heartbeat erasure recovery validation and portable record support come next. Verify exact marker membership, missing or altered erasure state, legacy record scope and recovery to a named WAL point with the reference offline. Then add administrator Settings and rehearse coordinated promotion with the policy disabled. MG-067/103 managed recovery and the wider lifecycle and release ledger remain open.
