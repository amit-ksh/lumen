# Static identity and capture-scope administration

Status: locally verified implementation, based on c1c96c7. MG-023/052/094;
FR-001/008/014/017/018/019/020, NFR-002/003/004/005/006/007/012. Existing
agentless/synthetic/metadata-only/human-investigation and provider boundaries
remain. All roadmap feature commitments are retained.

Inspected clean Git/AGENTS/state/roadmap/backlog, requirements/product/design/UI,
ADR-0013/0018/0016/0017 and actual mapping/segment schemas, routes, service,
resolver, session/generated client, history UI, manifests/migration0017, actual
tests and running services. All 13 doctor/service checks pass. Use repository
feature-plan, implement, database-auth and UI skills; source-time implications
are checked against the detection/identity rules without changing predicates.

Outcome: current administrators create capture-segment documentation and initial
static mappings, then review/publish scheduled or immediate active/retired
revisions with explicit confidence and rationale. All roles retain bounded
history, original address/time/author and stable device/segment scope. Scope
labels and high configured confidence never establish measured coverage or
hardware identity. Existing event/alert evidence is not reattributed.

One dependency is required before the UI: mapping inputs currently require a
client timestamp. An immediate client time is already in the past on receipt.
[ADR-0031](adr/ADR-0031-server-record-time-for-static-mappings.md) permits omitted/
null start to use the same authoritative server record time stored in the
revision, matching baseline publication. Explicit aware UTC schedules retain
their semantics. Validate the resolved interval and reject regressed server
record time against existing device/mapping/publication history. No migration
or resolver/rule predicate change is required.

Implementation order: contract/service dependency and real PG/unit/role/time/
rollback evidence; regenerate client and verify all old wire responses; bounded
mapping/segment drafts with explicit review; fresh parent/scope/latest loading
and acknowledgement-to-owned-history verification; actual desktop/mobile
positive/negative/conflict/post-commit-loss/role/session/history/clock/Axe flows;
full backend regression, relevant static/build/security/native preservation,
documentation and a scoped checkpoint commit.

Create and revision endpoints do not have operation receipts. Freeze the
reviewed request and prevent duplicate submits; never retry uncertain writes.
Reconcile using owned current metadata/history before another draft. Failed
required reads cannot create an empty or guessed replacement. A newer scheduled
revision supplies the draft; do not copy an older effective revision. Retirement
and exclusive expiry do not resurrect earlier mappings; changing stable device/
segment binding uses another mapping. Display overlapping mappings as potential
ambiguity, not an inferred authoritative assignment.

## Implementation and observed corrections

The server dependency is limited to inventory request schemas/service, generated
OpenAPI and typed validators. Four schema cases and 15 real PostgreSQL cases
exercise omitted/null active/retired approvals, exact stored record/source-time
edges, resolved-end validation, regressions against device/mapping/latest record,
audit-chain verification and rollback. Full regression passes **960 cases in
2304.67s**, **579 PostgreSQL / 381 other**, none skipped. All 64 API operations /
55 browser operations and every existing path/response schema remain unchanged;
only MappingCreate/MappingPublish start optionality changes. All **126 real wire
samples** pass. Migration0017, old fixtures/resolver/rules and locks are preserved.

Typed immutable drafts, common configuration validation/dialog/consent, mapping
editor/history and capture editor are actual UI source. Initial identity
confidence is blank; the administrator must choose it. Edits copy the latest
publication including schedules, retain stable binding and exclusive end, and
require a new rationale. New immediate start binds to server record time. Review
explains ambiguity, superseded schedules, retirement without resurrection and
original stored attribution. One sent request cannot be automatically replayed.
Create acknowledgements must match owned parent, actor, scope, exact first
revision and record time; publication acknowledgements must match exact reviewed
fields and owned parent. Failed acknowledgement reads classify the whole write
as uncertain. Current session epochs stop later reads after authority changes.

Initial targeted backend verification was 71 passed / 1 failed because a wire
sample expectation counted122 rather than126; the behavior samples passed.
Corrected expectation emits only counts on mismatch (avoiding credential-bearing
assertion representations), and wire verification passes. The ignored diagnostic
was sanitized of owned disposable credentials. No unrelated credential was read.

Initial browser verification was 1 passed / 17 failed. Fresh editor device
validation shared the parent screen query, triggering parent loading/unmounting
its own modal; worker restarts then encountered the unchanged login throttle.
A distinct read scope preserves independent fresh validation and parent lifetime,
including the existing device-detail baseline editor. A late test response-body
read was changed to begin capture when headers arrive. Edit review now restores
focus. Corrected identity verification passes **18 cases in 2.0m**. No rate/retry/authority
assertion was weakened. Full expanded acceptance evidence is recorded below; initial static React-ref errors were fixed with a context-backed gate
and local focus refs without suppressing lint rules.

This checkpoint does not complete a sprint or full application. Sensor credentials/registry,
user/audit/settings, native/scenario/capacity/restore/release, all retained P1/P2
and existing payload/image/provider/production gates remain required.

## Final local acceptance and limitations

| Actual command/check | Observed result |
|---|---|
| `pytest --require-postgres -q` | **960 passed in 2304.67s (38m24s)**; 579 PG / 381 non-PG; no skips |
| `python -m scripts.app_e2e` | **76 passed in 5.9m**, zero retries; all prior48 cases retained, 28 new; owned schema/services/private files cleaned |
| Existing browser prototype/transport tests | **8 passed in12.7s**, explicit runtime environment allowlist and separate output directory |
| `pnpm test:client` | **130 passed**, including22 new identity/acknowledgement cases and application test types |
| Python lint/format/strict types | Pass:201 Python files; mypy118 source modules |
| Frontend types/lint/format; `pnpm build` | Pass; generated API drift check and original prototype sync pass |
| API wheel/sdist | Build passes; all93 current Python modules match wheel bytes |
| Locked Python / pnpm audits | No known vulnerabilities; existing Zeek image findings remain a separate release blocker |
| Source secret scan | 470 text files / zero findings |
| Preservation/inventory/local links | 183 protected files unchanged;476 source entries /83 valid Markdown targets; all465 prior inventory entries retained |
| Normal developer environment | All13 doctor/service checks pass; migration0017 and existing normal data/credentials preserved |

The earlier combined run was75 passed /1 failed in6.8m. Its one failure was an
ambiguous baseline test selector: the new capture label intentionally reused the
same HTML-like safe-string fixture. The assertion now targets the actual
historical policy, retaining the exact value check. Visual review found touching
mobile capture action buttons; an explicit10px wrapping flex gap fixes their
spacing. The final76 run includes this correction, the historical assertion and
all positive/negative workflows. No product logic changed after that run.

Eight explicit synthetic screenshots, including both scroll positions of the
mapping review, are preserved in `artifacts/mapping-accepted-visuals`. Reviewed
scope, timing/confidence labels, safe wrapping, consent, viewport bounds, light
Hugeicons and separated mobile controls. Chromium/Axe/keyboard checks are finite;
they do not establish every assistive-technology or deployment behavior.

Changed source: inventory schemas/service and contract generation; shared
configuration validation/dialog, mapping intent/editor/history and segment
editor; device/visibility integration, existing baseline helper/editor and action
spacing; four browser files, typed identity unit cases, record-time PG cases and
wire samples. Documentation updates: this plan, ADR-0031, API/UI/risk/traceability,
roadmap/backlog/state and source inventory. Existing reference files, migrations,
resolver/rules, source producer, transport and dependency locks remain intact.

No new data class, payload/capture, provider credential/request, clinical action,
push, deployment or remote CI run occurred. There is no claim of zero defects,
clinical safety, production readiness, privileged-DB integrity or risk closure.
Complete sensor/user/audit/settings UI, native source/scenario/capacity/restore,
independent review, MG-107 image hardening and existing payload/provider/production
and retained P1/P2 gates remain. Next IDs: MG-024/025/026/052/056/094, then
MG-060-067/093/099 and all retained issues. See the current execution ledger.
