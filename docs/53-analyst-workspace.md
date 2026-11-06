# Real analyst workspace checkpoint

## Scope and implementation plan

MG-050/051/052/053/054/057/094; FR-001/008/013/014/015/016/017/019,
NFR-003/004/005/006/007/012 under ADR-0011/0017/0027/0028/0029/0030.
Starts at clean `782c46c`; all full [roadmap](28-implementation-roadmap.md)
commitments remain. Local increment acceptance passes; the associated Git
checkpoint records the reviewed changes. No whole-sprint/app acceptance is claimed.

Inspected AGENTS, state/roadmap/requirements/backlog, UI/product/design context,
supplied reference direction, current 64-operation contracts, session/query
scope, existing inventory/visibility components and browser tests, typed analyst
drafts and intent checks, migration 0017, manifests and owned service coordinator.
Initial all 13 doctor/service checks pass. No dependency/schema/predicate/provider
or collection change is needed. Use repository feature-plan, implementation and
UI skills; preserve light neutral/green surfaces and 36–44px summary Hugeicons.

Integrate real overview, observed device peers and exact event drilldown, typed
alerts/evidence/related cases, manual cases, immutable notes/history, assignment,
reasoned status/resolution and explicit reopen. Overview is the initial screen;
existing inventory journeys remain accessible and retain their assertions.
Viewer reads approved projections; raw events and human writes stay role guarded.
Show original source/receive clocks, confidence/severity/human state separately.
Navigation, filters, pages and draft intent belong only to the current session
epoch; current-authority changes clear them. Typed parent namespaces never merge.

Human actions freeze one original UUID/payload/expected version before sending.
An acknowledgement must match action/parent/UUID/version. Uncertain response
offers only explicit identical-intent retry or current-state reconciliation;
never automatically replay or invent a fresh operation. Conflict requires human
review. Resolution requires rationale; notes are safe immutable plain text.

Seed legitimate packaged synthetic scenarios into the coordinator's owned test
schema using actual machine routes and deterministic workers. Never seed the
normal developer DB from browser tests, reset shared storage, use real captures
or replace positive API responses with mock data. Exercise actual evidence and
complete workflow on desktop/mobile; negative interception may inject network
loss/error/conflict, while post-commit effects remain real PostgreSQL facts.

Gates: strict frontend/client/intent types and tests, format/lint/build, relevant
Python seed/worker/auth regression, real positive/negative/session/role/cross-tab/
response-loss/concurrency/filter flows, keyboard/focus/mobile/Axe/safe text and
visual inspection. Preserve API/locks/migrations and backend bytes; record actual
results, docs/traceability/risks and next IDs before a scoped checkpoint commit.
Remaining administration/baseline approval/audit/settings, full scenario/native/
capacity/restore/release/P1/P2 commitments and external gates stay required.

## Observed work and corrections

The twelve components, styles and current-epoch navigation are now in actual
application source. Existing inventory paths are preserved and tests explicitly
navigate from the new Overview default. The regular client gate includes the
16 immutable-intent cases: **90 total client tests pass**. The React ref displayed
in a rendered receipt reference was replaced with separate state; the original
imperative retry intent remains frozen. Type/lint pass; Python mypy118 and
lint/format200 pass. No generated API, dependency lock or migration is changed.

Owned browser setup now admits/replays/completes two reviewed packaged metadata
sources and drains real workers. Its exact PG evidence is tested under fixed and
advancing clocks. Final two PG/eight boundary cases pass in 21.15s. They prove
non-test target/schema rejection before writes, real disposable setup-account
authorization and forbidden unrelated environment/credential reads. A captured
clock was too early for real receive-
scheduled jobs; using runtime.clock fixes the actual coordinator. It seeds
enrollment 181 seconds earlier to expose an actual SYS gap; old sensor reads now
correctly expect Stale contact. No normal developer database is seeded.

Initial full browser diagnostic: 8 pass/18 fail in 8.1m, owned resources cleaned.
Corrected unstable human-field labels, semantic select locators, pagination
visible/accessibility names and old second-tab initial-screen expectations.
Same-section navigation now clears internal detail state. Geometry identified
mobile grid/sidebar automatic minimum widths: a configured 390px viewport
expanded to 470px. A zero-minimum grid track/sidebar corrects it; the assertion
uses the configured viewport instead of an already expanded innerWidth.
The first corrected retry could not create a schema because Docker/services were
stopped; restored the existing engine/containers and owned services without any
reset. Corrected desktop seven cases passed in 44.2s and mobile seven in 36.5s.

Expanded full-suite diagnostics were 26 pass/8 fail in 2.1m, then 32 pass/2 fail
in 2.0m. Reused credentials hit actual login/read budgets. Dedicated private
per-project setup accounts and per-journey API-provisioned users remove shared
actor side effects, including explicit session revocation. The remaining full
workflow exhausted reads because a global refresh started child reads just
before the parent loading state unmounted them. Parent-first refresh marks
queries stale without active refetch, then reads the detail; remounted panels
fetch current authorized data. The focused full workflows pass both projects
in 26.4s. Final safe counts show 83/84 browser GET attempts after initial login
for the complete eight-version journey (development Strict Mode included).
No production budget, counter, validation or assertion was relaxed.

## Final local acceptance

| Actual command/check | Observed result |
|---|---|
| `python -m scripts.app_e2e` through repository venv | **34 passed in 2.0m**, zero retries; owned resources cleaned |
| `pytest -m 'not postgres' -q` | **377 passed, 564 deselected in 107.53s** |
| `pytest tests/integration/test_app_scenarios.py apps/api/tests/test_app_scenario_boundary.py --require-postgres -q` | **10 passed in 21.15s**; two actual PG cases plus eight boundary cases |
| `pnpm test:client` | **90 passed**, application/negative contract types compile |
| `pnpm typecheck`, `pnpm lint`, `pnpm format:check` | Pass |
| Workspace `ruff check`, `ruff format --check`, `mypy` | Pass; **200 formatted files / 118 strict sources** |
| `pnpm build` including `api:check`/prototype sync | Pass; **64 total / 55 browser operations unchanged**, production route prerender contains no authenticated data |
| Locked Python/pnpm dependency audits | No known vulnerabilities; existing container image finding remains separate/open |
| `doctor.py --services` | All **13** checks pass; normal schema 0017 retained |
| Exact baseline preservation | **186** API/forwarder/runtime/contract/migration/fixture/transport/lock/boundary files identical to 782c46c |
| Source inventory/local Markdown targets | **459 entries / 80 valid targets** |
| Source secret scan | **453 text files / zero findings**; ignored private/runtime artifacts excluded |
| Source inventory/local Markdown targets | **459 entries / 80 valid targets** |
| Source secret scan | **453 text files / zero findings**; ignored private/runtime artifacts excluded |

The collected current Python suite is **941 cases: 564 PG / 377 non-PG**. The
562 pre-existing PG cases were not rerun for this frontend/test-producer change;
they retain CP52's actual 931-case full-run evidence with exact unchanged source.
No claim of a fresh full 941-case run is made. Logs are ignored local artifacts
named `analyst-app-final`, `analyst-nonpg-final`, `analyst-scenarios-final`,
`analyst-client-accepted`, `analyst-build-final` and `analyst-preflight`.

Six actual desktop/mobile overview, human case and keyboard-dialog screenshots
were visually inspected: light sage/white, large outline Hugeicons, readable
grouping, wrapping and 390px bounded layout, visible focus and usable dialog
controls. They and two safe endpoint-count reports are retained in ignored
`artifacts/analyst-accepted-visuals`; tests disable traces/video/login captures.
Screens show actual retained mutations across the shared owned schema, so mobile
inventory totals legitimately include the earlier desktop archived test record.
This is finite Chromium/Axe/keyboard evidence, not every assistive technology.

Changed files: twelve analyst components/shared styles, inventory/navigation/
layout/mobile track, owned scenario/test coordinator and isolated browser
fixtures, runtime intent tests, this record/state/roadmap/traceability/risk/UI/
test/design/README and generated source inventory. Original references and all
backend/contract/lock/migration bytes are preserved; the active prototype is
still explicitly labelled and syncs its existing icons/font in the build.

Remaining MG-023/024/025/026/040/055/056/094 administration and baseline approval,
native/lifecycle/scenario/capacity/restore/release, and all P1/P2 commitments
remain. Existing payload-sentinel authorization, MG-107/064 image hardening,
production/independent review and optional provider/key gates remain open.
No provider credential was read, no provider request made, and no capture,
payload probe, push, deployment, clinical assurance or risk closure is claimed.
