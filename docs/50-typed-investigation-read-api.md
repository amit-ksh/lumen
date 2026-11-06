# Typed investigation evidence checkpoint

## Scope, inspection and plan

Implements the read dependency of MG-053/054/094 under
[ADR-0028](adr/ADR-0028-typed-investigation-evidence.md), extending
FR-013/014/015/019 and NFR-003/004/006. Full human/manual create/attach,
notes/history/status/reopen/assignment, light Hugeicons screens and all retained
[roadmap](28-implementation-roadmap.md) features remain required. This is not a
completed sprint, full investigation workflow or release acceptance claim.

Inspected AGENTS.md, implementation/database/detection skills, state/audit/
roadmap/backlog, requirements/architecture/security/privacy/contracts, applicable
ADRs, both network and sensor models/workers, historical NET-003 evidence,
pagination/auth/rate infrastructure, generator/client and PostgreSQL/browser
harnesses, manifests, migration inventory and local processes. Initial checkout
was clean at `efc78df`. The environment skill applies to service recovery/build.

Plan: typed closed projections and queries; scoped bounded reads/cursors;
index-only migration; real PostgreSQL failures/collisions/history and generated
wire/client verification; full regression/browser/build/security gates; native
preservation/HTTP proof; record actual results and commit the achieved increment.
Review separately checked namespace/role authority, original evidence/counts,
pagination/query bounds and generated validation. These are internal reviews,
not independent assurance.

## Implemented behavior

Seven cookie-authorized GETs serve all three current browser roles:

- `/api/v1/alerts` and `/api/v1/alerts/{alert_id}`.
- `/api/v1/alerts/{alert_id}/evidence`.
- `/api/v1/alerts/{alert_id}/failure-snapshots`.
- `/api/v1/incidents` and `/api/v1/incidents/{incident_id}`.
- `/api/v1/incidents/{incident_id}/alerts`.

Details and nested reads require `kind=network|sensor`. Every returned record
has its own required constant kind; colliding UUIDs cannot select the wrong
table. Tenant and current session authority apply on every page/parent/join.
Viewer evidence is a reviewed selected-fact projection, never the full event
DTO, original input, counters/history, fingerprint, credential/hash/lease data
or arbitrary rule JSON. Full normalized metadata remains analyst/admin only.

Network alerts retain original rule/version/digest, device/responder, severity,
evidence and identity confidence, grouping bucket and source-time interval.
Evidence links positive evaluations to original event/source/sensor/segment,
endpoint/state, distinct source/receive/snapshot clocks, source/time quality
and stored identity/mapping/baseline references. Frozen rule definitions are
verified per request; missing catalog/evidence/counts fail safe unavailable.

NET-003 exposes paged immutable positive snapshots with their original bounded
count and exactly five distinct stored witnesses, original source/anchor and
policy references. Witness positions, endpoint/source/device and original
rolling interval are checked. History is not recomputed from current policy.
Missing witnesses or uncovered positive matches return safe 503; other rules
explicitly return `applicable=false`, not a purported empty NET-003 proof.

SYS-001 exposes the original sensor episode, declared mode/segment, enrollment,
basis heartbeat/sequence/server time, strict threshold, start/detection and
optional exact-next-receipt recovery. Int64 sequences are bounded decimal text.
No device identity or source event clock is invented. Contact recovery leaves
human status, version, assignment and resolution independent. Incident members
are scoped and checked against stored group/count or sensor episode bindings.

Lists merge two independently bounded indexed branches and order by immutable
`created_at, kind, id` descending. At most 202 candidate records are materialized
for a maximum-100-item result; this is live keyset browsing, not a snapshot.
Signed cursors include kind and bind tenant/user/purpose/canonical filters and
nested parent. Page-size changes are allowed. Legacy event cursor bytes remain
compatible. Closed filters include kind/rule/severity/device/sensor/created-time
and incident status. Unknown/duplicate queries, unsupported precision, UTC
overflow and invalid half-open intervals are rejected without value echo.

Approved reads share hash-only 120/user and 600/tenant per-minute budgets and
transaction-local three-second SQL deadlines. They do not change domain facts
or audit history; infrastructure budget counters intentionally change. These
are statement bounds, not whole-request or capacity guarantees.

Migration `0015_investigation_reads` adds only sensor alert/incident browsing
and positive-snapshot lookup indexes; downgrade removes only those indexes.
Earlier migrations and deterministic worker predicates remain unchanged.
OpenAPI has 51 operations, 42 browser-eligible. Generator support removes only
OpenAPI's discriminator routing annotation after verifying unique required
constant tags, local references and exact mapping. Strict `oneOf`, `required`,
`const` and closed-record validation remain; coercion/strict checks are not
disabled. Runtime tests reject missing/wrong kinds, mixed records, rounded
sequences and unexpected credential fields.

## Actual verification and corrections

Initial new PostgreSQL gate: 10 passed/four failures in 64.64s. The test helper
passed empty query arguments and erased a URL's required kind; preserved the
existing query when no new parameters are supplied. Focused API/wire/schema/
cursor rerun: **27 passed in 94.33s**, including all 42 browser operations/84
actual request-response pairs. Expanded current-authority/exact-sequence gate:
**29 passed in 91.96s**. These runs overlap and are not a complete regression.

An initial generator run rejected unsupported discriminator annotations; added
the checked structural translation above. Initial strict Python checks exposed
typed ORM/conditional-expression issues; corrected them without exclusions.
Ruff caught long lines before formatting. One client type-error fixture's
annotation moved to the wrong line under formatting; corrected its placement.
Final client type/runtime gate: **60 passed**, including seven new cases.
Complete Python lint/format and strict mypy passed (178 files/104 sources).
Frontend lint/types/format, production build, API/contracts sdist/wheel and both
exact locked dependency audits pass. The unchanged pinned Zeek image's failed
release scan remains an open gate; no clean image result is claimed.

The first complete regression process ended after an interruption; its handle
was missing, process inspection confirmed no pytest remained and its log ended
at 60% without a final result. Preserve that log as incomplete evidence. A fresh
mandatory-PostgreSQL run was started only after that verification. Final complete
regression: **837 passed in 1566.52s (26:06)**, **507 PostgreSQL / 330 non-PG**,
none skipped or failed; independent marker collection confirms the split.
Serial real application desktop/mobile browser/accessibility gate: **12 passed
in 47.2s**, owned resources cleaned. These are regression evidence for existing
inventory/configuration/contact workflows, not acceptance of the unimplemented
investigation screens. The [state ledger](implementation-state.md) records final
service/source/staging evidence.

## Native environment and preservation

One process-tree inspection did not execute: automatic approval review failed
because its service usage limit was reached. No bypass occurred. After the
stated reset time, normal approval succeeded and current process trees were
verified. Only owned API/web launchers were stopped. A preservation connection
timed out before any read/migration; Docker showed both MediGuard DB containers
had stopped. Started only those existing containers; no developer-volume reset,
other-repository operation or credential discovery occurred.

Native 0014→0015 upgrade preserved **426 rows across 43 tables** and the private
demo bundle exactly, before new logins. API restored as launcher **16036**;
successful production build restored web launcher **2184**; existing continuous
worker **21176** remains. First post-build doctor saw a cold-start web timeout;
the server then returned 200 and all **13 doctor/service checks passed**.

Actual HTTP proves all three existing synthetic roles page all **eight alerts
and eight incidents** exactly once and read typed details/evidence/snapshots/
membership with no-store. Kind/missing/logout negatives, viewer raw-event denial,
and exact current schema pass. Original domain-table hashes and private bundle
remain unchanged after excluding only intended session/audit/rate effects;
audit verification remains valid. No credentials are printed.

## Files, limitations and next issues

Changed implementation: new investigation schemas/service/router, shared
kind-aware pagination, approved-read budget/factory, three model indexes and
migration/head. Updated offline generator, OpenAPI/static/runtime browser
contracts, real wire integration, new PostgreSQL/unit and client cases.
Docs update API/data/privacy/risk/sprint/backlog/roadmap/environment/traceability/
state and the ADR. Ignored diagnostics contain preservation/native output and
package/test logs; no private artifact belongs in the commit.

Commands run include `pytest --require-postgres`, Ruff check/format, strict full
workspace mypy, `api-generate`/`api-check`, `pnpm test:client`, frontend lint/types/
format/build, uv package builds, hash-required pip-audit, pnpm audit and native
preservation/HTTP scripts. Final source/staging/browser/full-regression evidence
is maintained in the state ledger, with actual failures/unrun checks distinguished.

Preflight proves all 44 prior operations and 68 prior schemas exactly unchanged,
legacy event cursors byte-compatible, 14 earlier migrations/AGENTS/locks/reviewed
fixtures unchanged and all 80 API wheel modules byte-exact. Source scan: 406
text files, zero findings; inventory 412 entries and 73 existing local Markdown
targets; whitespace passes. Final staging verifies the exact 36-file review
scope and normalized bytes; ignored diagnostics/private files are excluded.

Next: MG-054/094 full manual/human workflow using a reviewed additive model and
real tenant/parent FKs; MG-050/053/054/057 real light Hugeicons analyst screens;
remaining scenario/native/live/capacity/restore/release and all P1/P2 commitments.
No human workflow mutation, UI acceptance, zero-error/compliance guarantee,
external AI, OpenAI key access, payload probe, live capture, push or deployment
is introduced. Existing approval/image/provider gates remain; goal stays active.
