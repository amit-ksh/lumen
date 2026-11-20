# Checkpoint 159 - Investigation retirement approval and receipts

[MG-066](22-issue-backlog.md) · [FR-016/018 and NFR-009/011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

## Administrator workflow

On schema 0030, use the same incident UUID and required `kind` query on each request. Supported kinds are `manual`, `network` and `sensor`. The server derives the tenant and current administrator from the session.

| Operation | Outcome |
| --- | --- |
| `GET /api/v1/incidents/{incident_id}/retention-expiry` | Reviews the current policy, hold, case and eligibility clock. Reading the review leaves the case intact. |
| `POST /api/v1/incidents/{incident_id}/retention-expiry` | Requires the original operation UUID, `confirm_content_retirement: true`, the reviewed `policy_version`, `investigation_version`, `hold_version` and `age_basis_at` copied from `retention_age_basis_at`. The caller supplies its current CSRF proof and allowed Origin. A successful approval returns the minimized receipt. |
| `GET /api/v1/incidents/{incident_id}/retention-expiry/operations/{operation_id}` | Retrieves the original audit-bound receipt for this tenant and typed case, including after normal case reads return 404. The request consumes the investigation read budget. |

A POST consumes both the investigation and administrator mutation budgets. The transaction locks the tenant and case, rechecks the current review, retires the content and records the approval with its audit event. It accepts a timestamp with an explicit zone and up to six fractional digits. Equivalent offsets describe the same reviewed instant. [Removal transaction](157-investigation-content-erasure.md) · [Restore evidence](158-investigation-retirement-recovery.md)

After a lost response, retain the case reference, kind and operation UUID and look up that receipt. A wrong case, wrong kind, unknown operation or foreign tenant returns 404. If the prior outcome is still uncertain, the original approver can submit the exact same request. Changing the intent or approver for the same operation returns 409. A different current administrator in the tenant can read the original receipt. A surviving approval with missing or mismatched receipt evidence returns 503 for reconciliation and requires investigation. The receipt contains structural identifiers, reviewed versions, retention period and timestamps. Human notes and case text stay out of it.

## Verification

- Before the routes existed, the same public POST reached the real application and returned HTTP 405. The initial API and recovery regression passed all 38 cases in 243.84 seconds, including all eight direct and portable recovery cases and both new requests through the generated JavaScript wire validators.
- A focused PostgreSQL run passed six cases in 41.93 seconds. The tests discarded the successful response after commit and recovered the original receipt. They also checked exact retry under concurrency, different-administrator conflict, cross-tenant and role denial, malformed and missing confirmation, stale clocks, audit rollback, an orphaned audit, a changed receipt and rate-limited requests.
- The final seven approval cases and eight recovery cases passed together in 81.66 seconds. An intervening hold and a disabled policy prevented retirement. The last microsecond before expiry was rejected and equality was accepted. Receipt lookup distinguished real network and sensor cases sharing the same UUID.
- OpenAPI and generated contracts describe 105 operations, including 96 browser operations. Ruff passed, formatting passed on 343 files, strict typing passed on 177 sources, and the API wheel and source archive built offline. The client suite passed all 348 cases. Web lint and the optimized production Next.js build passed.
- Two connected desktop and mobile browser journeys passed in 37.9 seconds. They exercised the existing administrator hold dialog, keyboard focus and accessibility on disposable services. The new retirement interface is the next increment.
- The inventory covers 858 tracked paths. All 16 changed local Markdown targets resolved, the staged whitespace check passed, and the local secret scan found zero findings across 15 whole paths and 6,028 added lines in five generated files.

## Next

MG-066 continues with the administrator consent dialog, retention period setting and durable receipt lookup in the dashboard, including receipt recovery after the case leaves the active list. Rehearse and then promote schema 0030 through the protected developer cutover. The shared developer demo remains on schema 0027. Later entity retention, managed recovery (MG-067/103), security and full release acceptance remain open.
