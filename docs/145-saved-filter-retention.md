# Checkpoint 145 - Private saved-filter retention API

[MG-066](22-issue-backlog.md) · [FR-018 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

The isolated candidate adds schema `0026_saved_filter_retention`. The policy applies only to the authenticated owner's saved filters within their tenant. Alerts and incidents are eligible for all signed-in owners. Network event filters require current analyst or administrator access. An owner who moves to viewer can still retrieve their past aggregate receipts. A new approval excludes their network event filters.

The optional period is disabled initially. The server selects eligible filters at or before its cutoff, using the last saved change and sorting from oldest to newest with the ID as tie-breaker. Reads and no-op saves preserve the last saved time. If the clock moves behind the recorded last saved time, changed saves fail before modifying the filter. Preview shows the current cutoff and the bounded count. Approval recalculates eligibility under the tenant writer lock.

## API

All paths below are relative to `/api/v1/saved-filters`. The server derives owner and tenant from the authenticated session. Browser mutations require CSRF and the configured origin.

- GET `/retention` reads the owner's current policy. With no policy, the version is zero and the period is null.
- PATCH `/retention` accepts the expected `version` and `retention_days` from 1 to 3650, or null to disable it. Save the period before reviewing cleanup. A no-op preserves the version.
- GET `/retention/preview` returns the current policy revision, server cutoff, count for the next batch and whether more rows qualify.
- POST `/retention/runs` accepts an `operation_id` UUID and the reviewed `policy_version`. Each approval removes up to 100 filters. Retry with the same reference and revision to retrieve the exact receipt. Reusing the reference with another revision conflicts.
- GET `/retention/runs/{run_id}` retrieves the original receipt for its owner. Other owners receive a not-found response.

Deletion, the durable aggregate receipt, per-filter markers and the approval audit commit together. A marker records the owner and tenant, filter and operation identifiers, resource, deleted version and last-saved time. Names and filter predicates are omitted. Migration rollback is available before any policy revision exists and refuses to discard policy history.

## Verification

- All seven focused PostgreSQL tests passed in 17.81 seconds. They check disabled defaults, owner and tenant isolation, current role, mutation protections, exact cutoff, no-op stability, concurrent replay, atomic write and commit failure, prior-schema preservation, model drift and downgrade refusal.
- All 170 PostgreSQL regression tests passed in 509.89 seconds across saved filters, schema and retention APIs, browser sessions, sensor credentials, heartbeat diagnostics and recovery.
- All 22 existing saved-filter Playwright tests passed on desktop and mobile in 1.6 minutes. The isolated lab cleaned its own resources. The tests exercise the existing browser workflow on schema0026. The new retention controls still need a browser interface.
- All 30 recovery record and CLI cases passed in 2.33 seconds. Ruff lint and format checks passed across 14 affected Python files, strict mypy passed across 172 sources, and generated API and browser contracts matched all 90 operations.
- All 344 client tests and web lint passed. The offline API wheel and source distribution and the pinned Node 24.22.2 production web build succeeded.
- The local secret scan had zero findings in 22 handwritten files and five generated contract diffs. The shared developer API readiness and dashboard returned HTTP 200.

## Next

MG-066 continues with direct and portable version 5 recovery. Bind approvals by tenant, owner and operation reference, check exact marker membership and confirm that erased owner records remain absent. The current verifier stops if it finds saved-filter cleanup receipts or approval audit history. Owner UI, isolated schema0026 cutover and promotion follow. The shared developer app remains on schema0025. Managed backup custody under MG-067/103 and the other retained lifecycles and release work remain open.
