# Audit review workspace

Status: locally verified, based on 59057c8. MG-056/057/062/094; FR-018/019/020 and
NFR-003/004/005/006/007/012. Depends on checkpoint 58's unchanged 67-operation
contract and ADR-0034. Backend checkpoint 58 is accepted and committed as 59057c8.

Inspected user/analyst administration, typed audit contracts, session/query
epochs, real browser fixtures, UI spec, PRODUCT/DESIGN and supplied reference
audit preview. Checkpoint 58 targeted auth/audit/wire regression passes 88 cases,
202 client cases pass and all 124 retained real browser journeys pass after the
authorization correction. Its complete backend acceptance passed 1038 cases;
Python/contracts/fixtures remain unchanged in this dependent consumer.

Outcome: admin-only light Hugeicons audit list/detail, bounded signed paging,
explicit exact action/resource/actor filters and an explicitly requested local
verification. Validate tenant, selected record, exact sequence/order/filter and
verification coherence before cache/display. No automatic verification, retries,
repair or audit mutation. Show last requested check time/head/count/bound and
distinct verified/invalid/incomplete/unavailable states. The persistent caveat
states that local verification cannot exclude privileged consistent rewrites or
verify later appends. Metadata fields describe names/codes only.

Plan: typed read-result checks; reuse light panels, tables, facts, pager and
session clearing; real desktop/mobile paging/filter/detail, all verification
variants/failure/reconciliation, corrupt scope/coherence, permission/session/
late-response, safe text/focus/Axe/overflow cases. Backend tampering remains
tested in real owned PostgreSQL; schema-valid response corruption in browser
tests checks UI handling, never claims database corruption. Run client/static/
build/browser/security gates, update UI/risk/API/traceability/state and commit
after the dependency checkpoint is accepted and committed.

Persistent allowlisted settings APIs/UI, larger verification/anchoring, full
native/scenario/capacity/restore/release/P1/P2 and external gates remain. No AI
enablement, foreign/global credentials, device control, capture, push or deploy.

## Current evidence and diagnostics

Typed client and application test compilation passes **224 cases** (22 new).
Initial bigint literals did not fit the existing TypeScript target; use exact
`BigInt` construction without changing the shared target. Filter draft input
typing now represents optional named fields, including canonical UUID case.
Initial focused browser acceptance was **8 passed / 12 failed in 2.3m**. Fixed
the wrapped selector label; scoped assertions away from Next's route announcer;
used the actual sign-in heading; tested failed detail refresh after first load;
and replaced stale content-length/encoding headers on simulated JSON corruption.
Those payloads must pass the actual generated schema before delivery. Corrected
focused run: **20 passed in 56.8s**, `artifacts/audit-ui-app-corrected.log`.

Visual review found optional tools pushed real records too far down. Native
disclosures now keep the tools compact, with applied filters labelled when
closed. The first complete run after that layout passed **142 / failed 2 in
7.8m**: Axe correctly caught result h3 after h1. Changed the result to h2 without
an Axe exemption; complete corrected acceptance is pending. Initial production
build and current lint/types/format pass; final build follows the browser gate.
The reference preview no longer falsely says the application chain is planned;
its entries remain explicitly illustrative and it performs no database check.

## Accepted local evidence

Complete application acceptance: **144 passed in 7.6m**, zero retries,
`artifacts/audit-ui-app-accepted.log`, driver77360 terminal0; owned resources
cleaned. All prior 124 cases remain and 20 audit cases are added. This covers
real pages/filters/details, verified/incomplete checks, schema-valid response
corruption, role denials, failed refresh and cross-tab late-result clearing,
plus retained application behavior. The invalid-result browser variant is a
transport simulation; actual PostgreSQL corruption remains in checkpoint 58.

Final supplemental desktop/mobile lifecycle: **2 passed in 25.7s**,
`artifacts/audit-ui-panels-final.log`, driver59646 terminal0, with keyboard
disclosure activation, focus, Axe, viewport bounds and explicit screenshots.
A 16px result gap fixed an observed tight button/heading grouping after the
complete run; affected journeys were rechecked, without another complete run
claim. Six reviewed synthetic views are in `artifacts/audit-ui-accepted-visuals`.

All **224 client tests** pass, including 22 new read/coherence/filter cases;
the same command compiles application tests. Final lint, production build,
API drift/prototype sync and formatting pass. Separate native browser/prototype
regression: **8 passed in 10.4s**, `artifacts/audit-ui-native-browser.log`.
Source secret scan: **497 text files / zero findings**; generated inventory
has 503 entries and retains all prior 498. All 13 doctor/service checks pass.
No dependencies changed; checkpoint 58's locked audits remain clean evidence.

Direct Git review confirms backend/forwarder/runtime/contracts/generated client/
lab producers/locks unchanged from 59057c8. API remains 67 total / 58 browser
operations and migration0017. Checkpoint 58's 1038 backend cases and 207-file
Python lint/format / 121-source mypy results are retained, not freshly rerun for
this UI-only increment. Existing normal API24920/worker1248/web24700 and DB
volumes/data are preserved. Next: MG-094 persistent allowlisted settings APIs/UI,
then complete retained native/scenario/capacity/restore/release/P1/P2 work.
