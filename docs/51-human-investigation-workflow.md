# Human investigation backend checkpoint

## Scope and plan

MG-054/094 implements the full retained human backend under
[ADR-0029](adr/ADR-0029-human-investigation-workflow.md): manual create/attach,
immutable notes/history, assignment, status/resolution and explicit reopen.
Supports FR-014/015/016/018/019 and NFR-003/004/006/012. All real light Hugeicons
analyst screens, scenarios/operations/release and retained
[roadmap](28-implementation-roadmap.md) features remain required. Backend
acceptance is not a completed sprint, full UI or application completion claim.

Inspected clean Git at `ec84265`, AGENTS, implementation/feature-plan/database
skills, state/audit/roadmap/backlog/requirements, architecture/privacy/security/
contracts and applicable ADRs; current network/sensor workers and models,
authentication/audit/pagination/HTTP boundary, migrations, generator/client,
real PostgreSQL/browser fixtures, manifests and services. Initial 13 doctor
checks passed. No new dependency/provider/key, capture or device-side capability.

Plan: compare registry vs per-kind duplicated workflow tables; document typed
FK/receipt/history invariants; additive frozen migration and exact backfill;
transactional services and all authorized APIs; real concurrency/rollback/
response-loss/tenant/FK tests and generated contracts; complete regression,
build/browser/security/native evidence; record actual results and commit only
after the applicable gates pass. Internal reviews are not independent assurance.

## Data and behavior

Six new tables: manual incidents, typed workflow handles, mutation receipts,
human history, notes and manual alert links. Existing automatic groups and their
uniqueness/evidence rules remain unchanged. New worker-created incidents register
their handle in the same transaction. Migration 0016 backfills only labelled
registration snapshots from existing parent facts; it fabricates no past human
actor/action. History exposes this initial-state anchor separately.

Handle PK `(tenant_id,kind,id)` binds exactly one real network/sensor/manual
parent FK, allowing equal UUIDs across namespaces. Notes/history/receipts and
links have real composite tenant/parent/actor/operation/action/version FKs.
History additionally binds its exact typed parent/actor/action to a transactional
audit entry through an additive audit unique constraint. No old fact/audit row is
rewritten. Nonempty workflow downgrade is refused; historical index/guard tests
exercise their specific revision in strictly owned isolated schemas rather than
dropping newer protected workflow data.

Manual investigations start empty with unknown derived severity. Explicit
attachments reference owned typed alerts, capped at 1000, without moving
automatic membership. Maximum severity derives from attached rule alerts only.
Manual activity uses human record time, never a fabricated network/contact clock.
Sensor recovery and later network evidence preserve human status/version.

Current analyst/admin authority, CSRF/Origin and owned typed parent are required
for every write. Existing tenant audit lock precedes parent row locking. Strict
expected human versions reject competing edits; every successful action advances
version and atomically records its receipt, history, audit and child rows. Open
and under_review may transition to each other or resolved with a human reason;
only explicit reasoned reopen changes resolved to open. Notes/assignment may
annotate a resolved case without changing its disposition. Redundant actions
conflict. New assignees must be active same-tenant analyst/admin users.

Operation UUIDs are scoped to the current actor/tenant and a domain-separated
keyed digest of the closed canonical intent. Identical retries return the
original immutable acknowledgement before version checks; changed intent conflicts.
Responses acknowledge the applied version and server `recorded_at` time, not
the latest incident or a physical WAL commit timestamp. Transaction completion
precedes HTTP success. Refetch current state after an acknowledgement or uncertain
outcome. Key rotation cannot cause an old operation to apply again.

Notes normalize Unicode before length checks, reject malformed/control text,
retain plain human content and author-name snapshots, and allow no edit/delete
API. Limit body to 4000 characters/16000 stored UTF-8 bytes and request to 65536
bytes. Notes pages cap at 50 to stay within the browser's 1 MiB response budget;
history/assignee/membership pages cap at 100. Notes/history page by immutable human
version, preserving chronology even when timestamps tie. Cursors bind current
tenant/actor/purpose/typed parent/filters. Prior event cursor bytes and prior
kind-first filter contexts remain compatible.

History exposes exact related note IDs/typed alert references, before/after human
state, actor snapshot, reason and version. Continuity, current state and child
counts are checked; missing/corrupt history or children return safe unavailable
and are never silently overwritten. This is application-layer immutability and
integrity checking, not independent protection against a privileged full rewrite.
New writes reject backward server time; original receipts can still be recovered.

All workflow requests consume the existing approved-request read budgets;
writes additionally share 30/user and 300/tenant per minute. Apply transaction-
local three-second SQL deadlines. These are statement bounds, not a capacity SLA.
Audit metadata contains field/action names/reasons, never note bodies or request
rows. Human text is untrusted operational metadata; synthetic-only/no-PHI demo
guidance and UI escaping remain required. No clinical advice or device action is
generated. External AI remains disabled under the repository credential policy.

## API contracts

Ten new browser operations (61 total/52 browser-eligible):

- `POST /api/v1/incidents` creates a manual investigation.
- `POST /api/v1/incidents/{incident_id}/alerts` explicitly attaches an alert.
- `GET/POST /api/v1/incidents/{incident_id}/notes` reads/adds immutable notes.
- `PATCH /api/v1/incidents/{incident_id}/status` changes human status.
- `POST /api/v1/incidents/{incident_id}/reopen` explicitly reopens.
- `GET/PATCH /api/v1/incidents/{incident_id}/assignment` reads/changes assignment.
- `GET /api/v1/incidents/{incident_id}/history` reads checked human history.
- `GET /api/v1/investigation-assignees` is a bounded writer-only active directory.

Existing incident list/detail/membership add `kind=manual`; alerts retain only
network/sensor kinds. All typed parents/queries remain closed; current viewers
read approved notes/history and only the selected assignee's minimal profile,
not the user directory or raw event details. Selected inactive assignees remain
truthfully visible; they cannot be newly assigned. User/tenant/secret fields are
excluded. Client static/runtime contracts are regenerated and every browser
operation must validate against actual PostgreSQL request/response samples.

## Verification record and corrections

Initial migration smoke exposed a missing repeated parent-ID expression in the
registration INSERT; corrected before any developer migration. Creation smoke
exposed JSON null vs SQL NULL for absent before-state; explicit nullable JSON
handling fixes it. Static checks caught typed ORM issues/import/formatting; no
checks are disabled. Test harness corrections include imports for new negative
cases and raw escaped JSON so malformed Unicode reaches the server rather than
failing in the HTTP test encoder.

Observed overlapping focused gates include: five smoke/schema cases in 16.40s;
four historical migration/index/guard cases in 16.71s; 21 adversarial cases in
55.88s; 24 workflow cases in 64.84s; five wire/schema cases in 15.26s; 15 targeted
contract/FK/text cases in 5.65s; an expanded 47-case gate in 134.73s. One later
expanded run had 44 passes/one new-test import failure, corrected before final
acceptance. These are not a complete regression. Client static/runtime gate:
65 passed. Python lint/format and full strict mypy pass for the current source;
latest exact counts/results are in the state ledger.

Final focused gate: 50 passed in 140.47s, including every 52 browser operations /
110 actual request-response pairs and extra manual projections. Ten SQLAlchemy
deprecation warnings led to removing an unnecessary tuple conversion; four
targeted history/child cases then pass in 19.88s without warnings. Full strict
mypy passes for 111 sources; Ruff lint/format passes for 188 files. Fresh frontend
lint/types/format and production build pass. Both exact locked dependency audits
report no known vulnerabilities. Initial `uv build --locked` was rejected by
the installed tool; supported offline API/contracts sdist/wheel builds pass
with the exact pinned build backend. No result is invented from a missing handle.

Controlled native 0015→0016 upgrade preserves all 438 original rows/43 tables and
the private bundle, adding eight labelled initial-state registrations and no
human actions. Freshly verified API/worker/web trees were stopped; all three are
restored and all 13 doctor/service checks pass. Actual HTTP with all three
synthetic roles intentionally creates one manual case, two typed attachments,
one note, assignment, resolution and explicit reopen. Eight exact versioned
actions/retries, related history/notes/membership/selected profile, nine unique
incidents, 409/403/401/404 boundaries and original domain/bundle preservation
pass; audit verifies. This small local exercise is not release/capacity evidence.

Complete regression, fresh app-browser/security/source/committed-tree evidence
must still be recorded in [implementation state](implementation-state.md) before
committing. No previous checkpoint's passing result is represented as a new
result here. Current API/worker run against 0016; inspect actual process identity
before service operations.

The existing CI job's 20-minute timeout was shorter than the prior verified
26-minute full regression alone. Increase it to 60 minutes, preserving every
mandatory command and pinned action. This accommodates measured local suite
plus build/browser overhead; it is not a claim of successful remote/Linux CI.

Compatibility/source preflight preserves 48 prior operations/80 prior schemas
exactly; only three incident GETs and the IncidentPage union add manual cases.
Four exact prior event encodings/decode and eight old kind-first filter contexts
match. AGENTS, both locks, all 15 prior migrations and reviewed fixtures remain
unchanged. Built API/contracts wheels match 87/4 Python source modules. Inventory
has 424 entries/77 existing local Markdown targets; 418 text files scan with zero
secret findings. Corrected diagnostic-only assumptions about `oneOf` and explicit
UTF-8 inventory reading on Windows; no product checks were weakened. Explicit
scope preview contains 52 reviewed files and no private/generated runtime data.

The first complete regression exposed an existing inventory test's unordered
audit query. An isolated run passed, then a bounded repeat reproduced the wrong
chronological-order assertion in 5.24s. Explicitly order that query by audit
sequence, retaining the exact created/updated/archived assertion. The new index
exposed an invalid SQL-order assumption; production chain verification already
orders by sequence. Reviewed scope consequently becomes 53 files. Corrected
complete inventory API gate: 17 passed in 57.85s, lint/format pass. Final complete
gate results are recorded below; the first run remains a diagnostic failure.

The first full mandatory-PG regression is terminal: **880 passed / one failed
in 2412.70s (40:12)**, solely the diagnosed original unordered inventory assertion.
No other failures or skips were reported. A fresh complete corrected-tree run
and serial real application browser gate were performed as recorded below.
Never relabel this first run as passing.

Fresh actual desktop/mobile browser transport gate: four passed in 9.5s for
current generated client cookie/Origin/CSRF/compression and malformed-response/
session/raw-error behavior using synthetic fixtures. Separate real app/DB
browser evidence is below; these four cases do not claim new analyst UI.

The first corrected-tree full run later lost its handle/process and stops at
98% with an error marker and no terminal summary. No full result or app-browser
success is inferred. After automatic approval review's usage reset, normal
review resumed without bypass. Actual Docker startup was briefly unavailable;
the developer DB recovered, the existing stopped test container was started
without a reset, and both became healthy. The exact marked source-session case
passes separately in 10.27s and all 13 service checks pass. A new complete run/
serial app-browser driver and actual results are maintained in the state ledger.

Post-recovery HTTP replay of the original stable human operation IDs also passes,
preserving the one intentional manual case, all original domain facts/private
bundle and valid audit. No extra case is created. This supplements local restart/
retry evidence; it does not complete MG-067 backup/restore or production DR.

Recovered complete mandatory-PostgreSQL regression: **881 passed in 2409.84s
(40:09)**, no failures/skips/warnings. Independent collection confirms 538 PG /
343 non-PG. Final source preflight/scan passes: 418 text files, zero findings,
unchanged prior contract/cursor/protected files, exact packaged source and
424-entry/77-target inventory/links. Serial actual desktop/mobile application/
Axe/keyboard/session gate: **12 passed (1.4m)**, owned API/web/schema/private
resources cleaned. The combined full/app driver exits **0**. This protects the
existing real inventory flows and does not claim the separate analyst UI draft.
Final stage scope is 53 reviewed files; verify normalized staged bytes/tree
before commit and include no ignored/private/runtime artifacts.

## Files and next work

Implementation: workflow models/registry/schemas/services/reads/router, manual
projections and typed pagination, minimal worker hooks, audit binding/action
types, HTTP/write budgets, Alembic environment/head/new revision; generated
OpenAPI/client and PostgreSQL/unit/wire/client tests. Existing migration tests
retain their original assertions through explicit historical revision helpers.
Docs/traceability/risk/privacy/API/roadmap/state are updated as evidence lands.

Next under MG-050/051/053/054/057/094: actual dashboard/observed-peer/reverse
alert-membership read dependencies, exact port drilldown and legacy cursors,
then integrate the real light Hugeicons overview/alert/incident/manual/notes/
history screens with current-role/epoch isolation, conflict/uncertain-outcome
reconciliation, safe text and keyboard/mobile/Axe/browser verification. Nine
separate ignored draft modules and 16 focused intent tests type-check/format;
they are unintegrated and do not establish real analyst browser acceptance.
Remaining inventory/admin, native/scenario/capacity/restore/release and all
retained P1/P2 features/gates remain required. No full application/zero-defect/
compliance/QNX-support claim, capture, OpenAI key access, push or deployment.
