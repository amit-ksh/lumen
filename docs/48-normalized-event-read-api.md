# Authorized normalized event metadata checkpoint

## Scope, inspection and plan

Implements the normalized-event prerequisite of MG-053/094 under
[ADR-0027](adr/ADR-0027-authorized-evidence-reads.md). Affects FR-007/008/014/015/019
and NFR-002/003/004/006. The full [roadmap](28-implementation-roadmap.md) remains:
unified network/sensor alert and incident evidence, manual create/attach,
notes/history/status/reopen/assignment, full light Hugeicons UI, scenarios,
operations/release and retained P1/P2 are still required. An event API does not
complete the analyst workflow or a sprint.

Inspected AGENTS.md, skills, state/roadmap/backlog, requirements/API/security
contracts, architecture, ADR-0007/0009/0017/0026, existing ingestion/mapping/schema/
role/rate/session code, generator/client and PostgreSQL/browser test harnesses.
Initial Git was clean at 66a6f10; existing API/web/worker and both DBs were running.
All 13 doctor/service checks passed. Read-only sandbox commands could inspect
source; pinned runtime/CIM/formatter access required approved escalation.

Three design reviews covered role/field boundaries, historical evidence and
precision, and cursor/SQL/deployment behavior. Future investigation records need
typed references because network and sensor UUIDs are not a shared registry.
Keep manual investigations and real composite parent FKs; do not relax existing
automatic grouping to fit manual attachments. Those dependent choices precede
future workflow coding. This increment exposes only current normalized events.

## Implementation

`GET /api/v1/events` and `GET /api/v1/events/{event_id}` require current analyst
or admin cookie authority. Viewer and sensor bearer cannot read them; foreign
IDs return the same safe missing result. Tenant predicates apply to event and
historical candidate joins. List DTOs and details use explicit closed projections;
accepted credential IDs, complete-facts hashes, authorization/lease data and
original input are excluded. These are normalized metadata, not original raw
Zeek JSON, packet payload, inferred service or device-internal telemetry.

Observed, received and snapshot timestamps remain separate. Selected device/
mapping/baseline IDs and ambiguous candidates come from the stored event, never
re-resolution against today's configuration. Device archive cannot erase that
history. Details cap the stored candidate list at 100 and expose the original
lower-bound/truncation flags. Missing required candidate history returns safe
503 rather than guessing. Null fields remain null; service remains null.

Int64 counters and exact decimal milliseconds serialize as bounded decimal text,
not JavaScript numbers. Decimal formatting avoids ambient-context rounding and
bounds coefficient/exponent work. Both normal and extreme values are covered by
actual PostgreSQL responses and generated client validators. The stored-column
precision fixture is labelled as such; it is not claimed native Zeek output.

Closed typed filters reject unknown/duplicate parameters, noninteger/out-of-range
page limits, malformed/naive timestamps, UTC overflow and invalid intervals.
Time filters are half-open and allow at most six fractional digits. A diagnostic
proved Pydantic accepted seven digits and silently truncated the boundary. The
server now explicitly rejects that shape; the generated browser constraint also
rejects it before sending. Positive equivalent timezone/IPv6 spellings canonicalize
to one filter context. Both UTC overflow and submicrosecond rejection are covered. Pages have at most 100 rows in descending observed-
time/UUID order, including ties. Domain-separated HMAC cursors bind position to
current tenant/user, purpose and canonical filters. Changing page size is allowed;
forged/foreign/filter-mismatched cursors fail without value echo. Key rotation
invalidates cursors. Authorization is rechecked for every request. This is live
keyset browsing, not a repeatable database snapshot under concurrent ingestion.

Authorized raw reads share hash-only budgets of 120/user and 600/tenant per
60-second window. Rejected authentication/role checks do not grant a budget.
Metadata SQL applies a three-second transaction-local statement deadline;
cancellation uses the existing safe 503 and rollback restores pooled settings.
This is an individual SQL bound, not a full-request/capacity SLA. Read requests
change infrastructure rate counters, not domain facts or the audit chain.

Migration 0014_event_browse adds only the tenant/observed-time/UUID index.
It has a reversible index-only downgrade and no fact/history rewrite. Existing
reader role/session/CSRF behavior and deterministic worker semantics remain.
The complete generated contract has 44 operations and 35 browser-eligible ones;
the new GETs require no CSRF proof. All 42 previous operations and 64 previous
component schemas compare exactly unchanged. Browser eligibility is not role
permission. No external provider or new dependency is added.

## Actual verification and corrections

Initial focused event/pagination/OpenAPI/foundation gate: **54 passed in 66.22s**.
After SQL timeout and current-authority cases: **29 event cases in 49.99s**.
Final malformed-time gate: **14 passed in 19.75s**, including both UTC overflow
edges; ambiguity cap: **1 passed in 4.35s**. These overlap and are not a claimed
combined run. Final event module contains 34 PostgreSQL cases, plus eight
cursor/filter unit cases. Early test-only corrections used the actual Device archive field
and kept a decimal fixture inside the supported normalized exponent bound.

Ruff/format **170 files**, strict mypy **100 source files**, schema/client drift,
frontend lint/types/format and production build pass. **53 client tests** pass,
including exact int64/decimal/time transport, rejected rounded counters and
unreviewed credential fields, and a tenant override refused before network IO.
The client gate includes submicrosecond rejection before IO.
Real desktop/mobile application/accessibility gate: **12 passed in 38.8s**, with
owned resources cleaned. Production build reran successfully after the precision
fix. API wheel source bytes match all **76 Python modules** exactly; API and shared
contracts distributions build. Both exact locked dependency audits report no
known vulnerabilities; the separate failed Zeek image gate is unchanged.
Final complete regression: **794 passed in 1298.25s (21:38)**, including
**490 PostgreSQL and 304 non-PG cases**, none skipped. Source
scan: **395 text files, zero findings**; inventory **401 entries**, **69 distinct
local Markdown targets exist**. All **13 doctor/service checks pass** after the
final build and service restoration. Final API/worker launchers are **16820/21176**;
final dashboard launcher is **11084**.

The first full candidate reported a failure in the exhaustive browser wire
harness, which still enumerated 33 operations. Its unchanged every-operation
assertion correctly caught missing event cases. The harness now prepares actual
reviewed source/ingestion data and submits both new request/response pairs to
the generated JavaScript validators: 35 operations, 70 pairs. Verification is
complete in the final focused gate: **47 passed in 75.21s**, covering current
event, wire, pagination and schema cases. Standalone cursor/filter unit gate:
**8 passed in 1.50s**. The candidate full run had **790 passes and one wire-harness
failure in 1206.89s**. The final 794-case run above includes all corrected and
added cases. No assertion was removed or excluded to obtain a green run.

Changed implementation files are the new `events` router/schemas/service,
shared pagination proof, analyst/rate dependencies, session-proof cursor domain,
factory registration, ingestion index and migration/head. Regenerated OpenAPI and
browser types/validators, expanded Python/real-wire/client tests and updated API,
privacy/risk/sprint/backlog/roadmap/traceability/environment/state documentation.
Verification commands actually run include Ruff check/format, strict mypy,
pytest with `--require-postgres`, API generate/check, client tests, frontend
lint/types/format/build, app browser coordinator, uv package builds, hash-locked
pip-audit, pnpm audit, source secret scan and inventory/link/whitespace checks.

Final staged proof verifies **36 files** match their normalized verified
workspace bytes. All **13 earlier migrations**, AGENTS.md, both locks and all
reviewed fixture inputs are unchanged. All **42 previous operations and 64
schemas** are identical; only the two reviewed event GETs are added. No unrelated,
private or generated runtime artifact is staged. See Git log for the checkpoint
commit identifier; this is local acceptance, not full release assurance.

## Native upgrade and API proof

Before any new read login, all **405 domain/infrastructure rows in 43 existing
tables** and the protected MediGuard bundle were digested. Owned API/worker were
paused, the DB upgraded 0013 to 0014 and model drift checked. Exact original row
and bundle digests match after upgrade; the expected Alembic revision is separate.
No reset, credential reissue or seed overwrite occurred. Restarted API launcher
**16584**, continuous worker **21176**. API was subsequently restarted as
**16820** to serve the final timestamp contract; worker remains **21176**. Paused only the verified dashboard tree
for production build, then restored dashboard launcher **16224**.

Actual loopback HTTP verifies viewer denial on list/detail, analyst pagination
of all **14 original events exactly once**, typed historical details, no-store,
separate clocks and machine-secret exclusion, missing-object 404 and revoked
reads after logout. Live OpenAPI matches the generated 44-operation contract.
Audit and private bundle remain valid; native login/logout intentionally create
session/audit/rate effects after the original preservation comparison. A stronger
post-read digest check verifies every other original domain/infrastructure table
exactly unchanged. Final live API also rejects a seven-digit fractional filter.
Normal network/detection/source facts are unchanged. No provider credential was used.

## Remaining work and risks

Next MG-053/054/094 dependency is authorized network/sensor alert and incident
evidence with typed references, then full human/manual lifecycle and real UI.
All other dashboard/admin/seed/scenario/capacity/restore/release and retained
features remain. Filter saturation, production pool/clock/privilege policy,
independent review and full-role browser acceptance are unproven. The SQL timeout
and small synthetic cases do not establish throughput or clinical assurance.
Missing/corrupt history fails safely; privileged SQL can still rewrite facts.

The rejected payload-sentinel exercise remains unexecuted and needs new explicit
authorization; MG-107/R-029 image findings remain a release gate. No OpenAI key
from cable/other repositories/global environment/profiles/credential stores was
read or reused. External AI stays disabled until explicitly supplied MediGuard
credentials and existing review/enablement gates. No real data, payload capture,
medical-device agent/control, push or deployment was used. Goal remains active.
