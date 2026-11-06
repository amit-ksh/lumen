# Monitoring read dependencies checkpoint

## Scope and plan

MG-050/051/053/054/057/094 under
[ADR-0030](adr/ADR-0030-monitoring-summary-and-observed-reads.md), supporting
FR-001/008/015/017/019 and NFR-002/003/004/006. All full
[roadmap](28-implementation-roadmap.md) features remain. Source begins at clean
d39938b; the prior human backend is committed with its actual evidence.

Inspected AGENTS, state/audit/roadmap/backlog/requirements, architecture/privacy/
API contracts, applicable ADRs and feature-plan/implementation/database skills;
current auth/shared tenant locks/budgets, sensors/health/credentials, ingestion/
historical attribution, network/sensor/manual membership, event queries/cursors,
migrations, factory/export/client/wire tests, manifests and actual services.
Initial 13 doctor/service checks pass. No new dependency, key, provider, payload
inspection, live capture or device-side capability is proposed.

Plan: freeze selected summary/peer/relationship contracts; additive reverse-link
index and preserved legacy cursor abstraction; implement real scoped aggregate/
group/FK queries and strict event port filters; actual PostgreSQL partitions/
boundary/history/role/tenant/cursor/concurrency/timeout tests; regenerate and
exercise every actual browser wire pair; full appropriate gates and native
preservation; update docs and commit only with recorded evidence. Current status
is implemented with the observed local acceptance below. The explicit source
scope is committed after final byte proof; use Git log for its commit identifier.

## Interfaces and limits

- GET /api/v1/dashboard/summary: exact retained-record counts, receipt-health,
  identity and distinct time summaries; explicit unverified coverage.
- GET /api/v1/devices/{device_id}/peers: original attributed observed endpoint/
  segment groups, confidence/clock counts, exact source/receive ranges; max 100.
- GET /api/v1/alerts/{alert_id}/incidents?kind=network|sensor: actual typed
  automatic/manual memberships only; max 100 and scoped typed cursor.
- Existing event GET gains strict optional origin/responder port filters.
  Absent new fields preserve the previous canonical filter context.

All-role summaries exclude raw counters/history/input and credential/internal
fields. Raw event detail remains analyst/admin only. Existing shared read
budgets and SQL deadlines apply. Output bounds do not prove aggregate-query
capacity or production clocks. Source/capture/identity/severity/human status
remain independent. All verification/results and next issue IDs are maintained
in [state](implementation-state.md); unimplemented UI and release gates remain.

## Implementation and observed evidence

The monitoring package implements selected aggregates and original attributed
endpoint grouping. Reverse membership follows the existing unique automatic
links and indexed explicit manual links. A dedicated real-endpoint cursor uses
the shared bounded proof transport; existing position bytes/absent-port event
contexts are preserved. Event ports accept strict decimal integers in 0..65535.
Generated contracts expose 64 total/55 browser operations. One annotation-order
error was caught by the strict generator and corrected; no validator was relaxed.

The reviewed `peer-edges` fixture adds five hand-authored metadata records/four
endpoint groups, reserved IPv4/IPv6, TCP/UDP and both port limits. Exact expected
NET-001/002 matches and absence of NET-003 are tested under the documented
baseline. Altered unreviewed test records were correctly rejected; replaced them
with this reviewed source, retaining admission. Original fixture bytes remain.

Monitoring integration suite: 21 passes in 100.55s, covering contact/credential/
clock/180-second boundaries, all roles/tenant/authority, exact selected groups,
port drilldown, archive preservation, typed actual links, counts, bounded/closed
queries, rates, SQL timeout rollback, original protocol and concurrent archive
serialization. A following 48-case focused schema/catalogue/wire/multi-segment
gate passes in 16.60s; a separately added reverse cursor scope test passes in
6.26s. Runs overlap. Complete mandatory-PG regression: **931 passed in 1725.14s
(28:45)**, including **562 PG / 369 non-PG**, no failures, skips or warnings.
Driver 31202 is terminal 0; actual log is artifacts/monitoring-full-regression.log.

Client static/runtime 74 passes; all 55 actual browser operations/118 wire
request-response samples validate. Mypy 117 sources, corrected Python lint/
format, frontend lint/type/format, web build, offline API/contracts distributions
and both exact locked dependency audits pass. Native 0016→0017 index upgrade
preserves all 495 rows/49 tables/private bundle exactly; drift check passes.
Updated real API serves the current schema. All three roles verify actual totals,
endpoint drilldown and bidirectional case membership; original domain data and
bundle remain unchanged and audit valid. Repeat 13 doctor/service checks pass
after a cold-start liveness miss. Full current evidence/handles are in state.

Actual app desktop/mobile/keyboard/session/Axe preservation passes: **12 in
44.4s**, owned resources cleaned. Current browser-client transport: **4 in 4.7s**.
Preflight proves all 61 prior operations unchanged except two additive event
parameters, all 100 old schemas unchanged, 16 exact old cursor encodings/decode
and three original event-filter contexts, both locks/AGENTS/all 16 prior
migrations and original fixture/manifest bytes preserved. Built API/contracts
wheel bytes match 93/4 Python modules and the new fixture. Inventory/link check:
439 source entries/79 existing local Markdown targets. Source scan: 433 text
files, zero findings. Windows diagnostic decoding was fixed with explicit UTF-8;
the preserved reference filename/content were not changed. Final lint/format
passes for 197 Python files. Collection: 931 cases, 562 PG/369 non-PG.

Read-only EXPLAIN ANALYZE covers 12 actual selected queries over 14 retained
local synthetic events, execution 0.019–0.110 ms. Small local plans are not
production capacity or release-latency acceptance. No extra index beyond the
required missing manual reverse key is justified by this small sample.

The explicit stage scope is 44 reviewed files, with normalized source/index byte
proof; ignored private/runtime/UI drafts are excluded. Final source scanning and
doc evidence are recorded in state before commit. Aggregate page bounds do not
prove production scan capacity, latency or full release acceptance. Next issues remain
MG-050/051/053/054/057/094 analyst UI and MG-031/090/093/099/067/064/065 plus all
retained roadmap features. AI stays disabled pending a repository-supplied key
and the existing enablement review; no unrelated credential is accessed.
