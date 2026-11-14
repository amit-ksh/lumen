# Checkpoint95: Selected metadata CSV preparation API

Scope: FR-023/MG-082 under [ADR-0037](adr/ADR-0037-selected-metadata-csv.md),
with FR-018/019 and NFR-002/003/006/012. MG-061 acceptance also receives a
reproduced scheduling-race correction in its existing test. Implement the bounded server contract,
transactional minimized audit and generated browser contracts, verify real
PostgreSQL/HTTP behavior, then record a checkpoint. Browser selection/download
is the next increment; no whole issue, sprint, release or application closes.

## Behavior

Analyst/admin sessions POST /api/v1/exports with events or incidents and 1-100
unique (kind,id) keys. Events use event; incidents support network, sensor and
manual, including identical UUIDs across different kinds. The response preserves
selection order. A tenant-scoped SELECT or incident UNION observes one statement
snapshot; foreign/missing selections fail all-or-nothing with a generic 404.
Sensor credentials, viewers and foreign sessions have no export authority.
Origin/CSRF/session checks remain authoritative. Query/unknown body fields,
duplicates and mixed resource selections fail closed. Pre-parse body cap is
16 KiB, including the trailing-slash alias. Dedicated budgets are 10/user and
100/tenant per minute; SQL statements have a three-second deadline.

The existing typed JSON transport returns an ephemeral file receipt with export
UUID, server preparation time, exact selection, column version 1, fixed filename/
media type, row count, UTF8 byte length/content and content SHA256. Every receipt
and CSV row is labelled synthetic_lab. CSV is at most 128 KiB, never truncated,
with no-store HTTP responses, UTF8 BOM, CRLF, quote-all fields, doubled embedded quotes and an apostrophe
before every recorded value. Empty values remain empty fields; zero, bigint,
Unicode, commas and embedded newlines retain literal values. These text markers
are intentional. External spreadsheet editing/resaving can reinterpret cells;
[R-030](12-risk-register.md) remains open. No universal formula-safety claim.

Version 1 event columns: data_scope, id, observed_at, received_at, snapshot_at,
source_type, clock_basis, fixture_id, sensor_id, capture_segment_id,
source_session_id, origin_ip, responder_ip, origin_port, responder_port, transport,
connection_state, time_quality, identity_status, identity_method,
identity_confidence, device_id, baseline_reason.

Version 1 incident columns: data_scope, kind, id, title, summary, status, version,
assigned_user_id, resolved_at, resolution_reason, created_at, updated_at,
first_seen_at, last_seen_at, time_basis, severity_max, alert_count.
Manual source times/severity remain absent; human record time is explicit.
Network source times and sensor server times remain distinct. No payload,
credential, process/device-internal fact or clinical control is introduced.

## Audit and compatibility

The same transaction appends export.prepared under metadata_export before
content returns. Actor/request/export UUID bind the receipt. Stored metadata
contains only resource/count/column version and selection/content hashes, never
CSV, addresses, titles or selected IDs. Audit failure rolls back; no success
receipt is returned. Preparation is not proof of file delivery. Explicit retries
can produce another preparation audit; no stored file/job or automatic retry.

Historical audit storage, three-field replies and canonical hash encoding v1
remain byte-compatible. Only export rows require the additive strict metadata
leaf. Producer/read/client consistency checks reject mismatched action/resource/
metadata. The exact browser-wire gate exercises both resources and export audit
list/detail through generated JavaScript validators, with 150 real request/
response samples. All 71 API operations are classified, including 62 browser
operations; the export operation requires CSRF and no session replacement.
No dependency, migration, private-file, source-pin or developer database change.

## Verified local server increment

Actual proofs are local artifacts/checkpoint95-*.json and the incremental
functional log. Workspace lint/format, strict mypy over 137 source files,
contract drift, 247 client cases, frontend types/lint and production build pass.
All 32 focused export/OpenAPI contract cases pass. The exact 150-sample real
browser-wire regression passes after adding the new operation's required cases.
Functional coverage passes for every one of the 1,317 selected non-capacity
cases across the two recorded segments: 943 unchanged prior passes and 374 final
passes in 699.11 seconds. Source/test hashes remain unchanged within each segment;
both changed test files were fully rerun. The standard JUnit receipt confirms
374 passes with no failure/error/skip and exact selected-case identity. One
console-line parser missed a prefixed result; its failed driver receipt remains
archived, while JUnit reconciliation supplies the complete result. No passing
uninterrupted full-suite run is claimed. All 13 final doctor checks pass.

Commands actually run include `python -m pytest --require-postgres -m "not capacity"
-vv -x --durations=15`, the explicit 23-file remaining run recorded in the coverage
proof, `python -m mypy apps/api/src apps/forwarder/src packages/contracts/src
packages/runtime/src scripts`, `python scripts/mg.py api-check`, `pnpm test:client`,
`pnpm format:check`, `pnpm lint`, `pnpm typecheck`, `pnpm build` and
`python scripts/doctor.py --services`. Ruff/format cover maintained source and the
two corrected test files. Final secret scanning uses the existing narrow filters;
handoff link/inventory and staged-source receipts accompany the checkpoint.
Dependency locks and active runtime/fixture inputs are unchanged; existing
scan findings and review gates remain applicable, without a fresh scan claim.

The first full run hit its local 1800-second observation deadline without a
complete result. The next stopped at the strict new-operation wire coverage
failure after 599 passing cases. Both failures are retained in timeout/wire
proofs and the archived wire log; no assertion or operation exemption was added.
The subsequent uninterrupted run passed 977 cases before exposing an existing
authorization-deadline test race. The test released its holder on a submission-
time timeout before a delayed HTTP request attempted the row. A pinned three-
second startup delay reproduces the original HTTP200 failure. Synchronizing with
the actual SQL attempt retains the same <2s bound, expected 503, rollback and
chain checks. All six cases pass normally and with the delay; a deliberate test-
connection override disabling the real SQL lock deadline still fails with HTTP200.
No production timeout or authorization code changes.

A separate coverage-selection assertion caught an unstable test ID containing a
random synthetic credential URL. Explicit origin-case IDs preserve all random
values/assertions and avoid including them in future case names. The failed
selection attempt launched no tests. Both changed test files are fully rerun.
The remaining 374 cases in 23 files plus 943 unchanged prior passes must cover
all 1,317 selected functional cases. Final segmented coverage passes;
no uninterrupted full-suite pass is claimed. Core/test hashes bind the segments.
Logs and exact coverage plan/proof are artifacts/checkpoint95-functional-*.

## Remaining acceptance

Next: FR-023/MG-082 browser selection/download controls, current-page/filter
scope, session/unmount cancellation, matching receipt validation, literal-copy
notice, light Hugeicons styling, keyboard/accessibility and real browser file
acceptance, including export audit detail facts. MG-097 saved filters/richer
notes remain separate retained work. Cached older browser bundles must refresh
with the generated contract when the new action becomes available; strict old
validators intentionally reject unknown actions rather than guessing their facts.
Full capacity, remote CI, independent/fresh-machine release, existing Zeek
SBOM/advisory/retention, provider/capture and every other P1/P2 gate remain open.
No external AI or OpenAI credential is read or enabled by this increment.


Inspected: [requirements](02-requirements-and-acceptance.md),
[retained roadmap](28-implementation-roadmap.md), affected contracts/privacy/threat/
risk/quality records, ADR-0007/0012/0034/0037, current manifests/migrations/services,
shared auth/body/transaction/audit code, event/three incident models, browser
transport/validators and their real wire/role/tenant/concurrency fixtures.
Changed: the exports module/route, additive audit producer/read/client contracts,
pre-parse cap, generated artifacts, exact operation/wire tests, CSV boundary tests,
two reproduced test-harness issues and affected documentation/traceability.
