# Inventory and historical static identity checkpoint

5 November 2026. MG-022/023 server/API increment, with current-resource MG-013/015/021/061/094 coverage. CP5, browser inventory UI, seed, sensors and persisted event attribution are not complete. All [retained features](28-implementation-roadmap.md) remain in scope.

## Requirements, inspection and plan

Implements the current server portion of FR-001/008/018/019, NFR-002/004/006/012; see [requirements](02-requirements-and-acceptance.md), [traceability](traceability-matrix.md), [ADR-0007](adr/ADR-0007-tenant-scope-from-day-one.md), [ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md), [ADR-0012](adr/ADR-0012-browser-authentication-and-session-lifecycle.md) and new [ADR-0013](adr/ADR-0013-inventory-and-historical-static-identity.md). Addresses current inventory aspects of TH-005/006/008/015 and R-002/006/022; these risks remain open for subsequent consumers and deployment.

Inspected AGENTS.md and applicable implementation/database-auth skills, clean Git baseline `d676d1b`, manifests/locks, prior migrations/models/repositories/audit, authentication/HTTP boundary, running services and tests, architecture, scope, data/identity contracts, fictional profiles, API plan, roadmap and risks. Before coding, all 117 committed tests and all 13 doctor/service checks passed. Plan: record history/cancellation/archive decisions; add constrained tenant schema and typed contracts; implement audited admin writes/read authorization and resolver; test migration/role/tenant/time/concurrency/rollback; verify local upgrade/health/build/scans; commit the completed increment.

## Implemented scope

- New inventory module: `models.py`, `schemas.py`, `service.py`, `router.py`, `resolver.py` under `apps/api/src/mediguard_api/inventory/`. Additive `0004_inventory.py` creates capture segments, devices, stable device/segment mappings and immutable mapping revisions. Earlier migrations are unchanged. Migration template now preserves generated dialect imports and disables destructive downgrades by default; reviewed the generated migration before applying it.
- Devices have stable tenant-unique asset tags, editable bounded name/profile/description, optimistic versions and one-way administrative archive with reason/time. Three supplied fictional profiles plus `other` are supported. No device-internal telemetry, clinical behavior or device action is implied. Archive preserves rows/history/references; no DELETE or restore endpoint is exposed.
- Capture segments contain tenant-unique slugs and bounded name/scope documentation. Scope documentation is not measured live coverage. Segment bindings are fixed for a mapping; create another mapping to change device/segment association.
- Every mapping publication appends a versioned address/confidence/state/rationale/author/recorded/effective snapshot. A current version is required. Ordinary HTTP cannot backdate before server time. Active/retired state, future scheduling and cancellation are supported without changing earlier rows. UTC half-open intervals use inclusive start/exclusive end.
- Internal resolution uses authenticated tenant, trusted capture segment and source time. First choose the highest mapping version with start <= source time, then filter state/address/end/archive time. A newer expired/retired/address-changed revision never revives an older revision. Later versions can cancel older future schedules. One match yields its exact revision/device/confidence; zero or multiple matches remain unknown/ambiguous. Ambiguity returns at most 100 candidate IDs and an explicit count lower bound/truncation flag. Same-device duplicate mappings are also ambiguous. An archived device still resolves before its archive instant, and never at/after it.
- Composite tenant FKs protect mapping device/segment and revision mapping/author. RESTRICT deletion preserves referenced inventory. Host-only PostgreSQL INET addresses, enum/text/version/interval constraints and archive reason consistency are enforced. Domain services acquire the tenant head before writes, including internal provisioning. Writes and minimized audit share one commit; optimistic concurrency and commit-before-response are inherited from authentication.
- Seven read operations permit admin/analyst/viewer; six mutation operations require admin plus Origin/CSRF and the shared 30/minute mutation budget. All object/nested/filter lookups and writes use server-derived tenant scope. UUID/version pages cap at 100, auth/inventory bodies at 4 KiB. Strict contracts reject body authority overrides, unsupported profiles, invalid/non-string IPs, prefixes/zones, naive/numeric time, bad intervals and null/unknown edit fields. Returned labels remain untrusted data for eventual UI encoding.

## API contract

| Resource | Implemented operations |
|---|---|
| `/api/v1/capture-segments` | GET bounded page; POST create |
| `/api/v1/capture-segments/{id}` | GET detail |
| `/api/v1/devices` | GET bounded page (`include_archived`); POST create |
| `/api/v1/devices/{id}` | GET; PATCH known fields with `version` |
| `/api/v1/devices/{id}/archive` | POST `version` and bounded `rationale` |
| `/api/v1/device-mappings` | GET bounded page/authorized device and segment filters; POST initial active mapping |
| `/api/v1/device-mappings/{id}` | GET stable binding/current published version |
| `/api/v1/device-mappings/{id}/revisions` | GET version page; POST full active/retired snapshot with current parent `version` |

Mapping list/detail versions describe publication order, not a claim that a scheduled revision is effective now. Read the revision effective times/state. There is no public resolver or source-time/tenant override route. Future ingestion will persist selected revision references; that integration is still pending. Exact typed request/response schemas are emitted by `/openapi.json`.

## Observed verification

Initial focused contracts/migration run: 27 passed. First inventory API run: 16 passed and one test-helper failure; corrected duplicate fixture keyword handling. Revised API/history suite: all 27 passed. First expanded complete suite: 174 passed in 119.95 seconds. After adding strict numeric-IP rejection and a multi-device/multi-segment case, **the final complete `python scripts/mg.py test-db` run passed all 176 tests in 123.62 seconds, including 93 real PostgreSQL tests; none skipped**.

Tests cover every endpoint without auth, all roles across current reads/writes, every mutation's CSRF/Origin, foreign detail/nested/filter IDs/cursors and parent references, safe errors/body bounds/duplicate labels, archive and retained reads, version conflicts and concurrent edits, five injected commit-failure paths, direct foreign device/segment/mapping/author FKs, SQL NULL archive-reason rejection and RESTRICT deletes. Historical tests cover exact microsecond start/end boundaries, UTC normalization, IPv6, unknown/ambiguous identity, same-device duplicates, 100-candidate bounds, future cancellation/rescheduling/equal starts, no resurrection, archive history and atomic backdate rejection. Migrations test empty/prior upgrades, no drift, existing user/session/audit preservation and subsequent chain append.

Ruff check/format and strict mypy (35 source files) pass. API wheel/sdist build passes. Locked requirements export plus `pip-audit --disable-pip --require-hashes` reports no known vulnerabilities. No dependency changes were required. Final full-suite, source/link/diff checks and actual dev migration/live checks are maintained in [implementation state](implementation-state.md). The unchanged frontend build/browser/accessibility checks were not repeated; prior [prototype evidence](30-ui-reference-review.md) does not establish real inventory UI acceptance. CI is configured but has not run remotely. No push/deployment occurred.

After the full gate, `python scripts/mg.py db-migrate` applied `0004_inventory` to dev without resetting storage. Restarted only the owned API (process 7788). `python scripts/doctor.py --services` passed all 13 checks. Actual HTTP live/ready returned 200 with `stage: schema`; devices/segments/mappings without authentication returned 401/no-store; the live 4 KiB body boundary returned 413; generated OpenAPI exposes all 13 typed inventory operations. Successful authenticated behavior is proved by the real PostgreSQL/API suite; no default dev account or successful browser inventory flow is claimed.

## Remaining work and limits

Design review found a future-schedule cancellation conflict before acceptance: ordering solely by effective start would prevent cancelling an older scheduled revision. ADR-0013 and the query now order eligible revisions by publication version and test cancellation, same-time versions and no resurrection. The initial autogeneration template omitted dialect imports; fixed the template/new migration before migration testing. No applied migration was rewritten, and no test was weakened.

Immutability is enforced by the application API; privileged SQL can still rewrite rows and remains outside its assurance. Restricted deployment DB roles, independent review, retention, clock synchronization and query/capacity measurements remain release/operations gates. Do not infer hardware identity, total visibility, zero defects or production/clinical assurance. Metadata and rationales remain sensitive even without payloads. No patient/customer data or live capture was used.

Next: MG-024/025/026 sensor registry/hash-only one-time credentials, rotation/revoke and server-timed heartbeat; MG-014 deterministic synthetic seed once these entities exist. Baselines, durable ingestion/detection, real light/Hugeicons UI, full browser flows and CP6–11 work remain retained. `seed-demo`/forwarder/replay still report unimplemented rather than fabricating data or success.
