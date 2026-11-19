# Checkpoint 155 - Closed-investigation retention period and timing review

[MG-066 and MG-067](22-issue-backlog.md) · [FR-016, FR-018, NFR-009 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

## Evidence dependencies

A read-only PostgreSQL catalog query on the deployed synthetic schema0027 found 28 restrictive foreign keys touching the 10 investigation and membership tables. These constraints and the actual detector call sites define which data a future expiry approval must preserve.

| Records | Observed dependency |
|---|---|
| Network investigations and original alert membership | `incident_alerts` binds the tenant, investigation, device and alert. The worker finds the existing group by device, peer, service and bucket. Failure-window processing finds the group through the original alert membership. Both paths need stable correlation and positive evidence. |
| Sensor investigations | A case binds to the alert and episode. The gap worker requires the existing case by episode and updates its last observation on recovery. Removing the case while the episode remains would leave the recovery path without its required provenance. |
| Manual investigations and attached alerts | Attachments bind the manual case and its exact human action to a network or sensor alert. The alerts and their automatic grouping have independent lifecycles. An investigation expiry decision needs a separate scope for the human attachment. |
| Shared notes, holds and operation receipts | The typed handle restricts all three case parents. Each history row binds its original receipt and audit. Notes and manual attachments bind their exact history. Hold revisions bind their typed case and actor. Version 6 recovery needs both decisions when an active hold is later released. |

A future expiry transaction must preserve automatic group and episode identity, original alert membership and rule evidence, minimized audit and exact hold provenance. It must distinguish authoring and annotation content from the detector-facing records used for replay and recovery. An earlier operation or late worker job must respect a recorded retirement. Verify those behaviors and absence of approved removed data with a policy-bound receipt before making cleanup available.

## Timing contract

Schema0028 adds `closed_investigation_days` to the existing immutable administrator policy revisions. It defaults to unset and accepts a whole duration from 1 to 3650 days or an explicit null. The current version, administrator, CSRF, rationale and minimized audit follow the same policy path. Other entity periods retain their own values. An earlier downgrade is exact while the column has no recorded use. A stored setting or its original approval audit prevents downgrade.

Administrator GET `/api/v1/incidents/{incident_id}/retention-expiry?kind=manual` returns the typed case and current investigation, hold and policy versions. Use the other two kinds for their respective cases. The review reports held, unresolved, unverified closure, disabled period, age not reached, or age reached. The retention age basis requires the current workflow closure, the corresponding human transition, its exact receipt clock and a successful tenant-bound audit. A migrated initial-state snapshot alone leaves closure unverified.

The age basis is the latest of human resolution, last update and explicit hold release. UTC server time and policy determine the cutoff. A timestamp equal to the cutoff satisfies the period. A future resolution or reported age basis stops the review. An active hold suppresses the age basis, and reopening returns the case to unresolved. `age_reached` qualifies timing for the subsequent evidence and approval review. The assessment exposes typed references and clocks.

For a disposable API check, sign in as administrator and read the current policy version. PATCH `/api/v1/retention-policy` with that version, `closed_investigation_days: 1` and a synthetic rationale using the signed-in session, Origin and CSRF. Create and resolve a synthetic manual case. The typed review shows the approved period and `age_not_reached`. Place a hold and recheck the same case for `held` and an absent age basis. Release the hold and compare the new basis with the release receipt. Use the isolated test clock in the automated cases to reproduce the exact cutoff and its immediately preceding microsecond.

```powershell
.venv/Scripts/python.exe -m pytest --require-postgres -q tests/integration/test_investigation_expiry_review.py
```

## Verification

- The initial API test reached the real route and found the timing review absent. The first implemented run passed eight PostgreSQL cases in 52.34 seconds, covering the new review, administrator policy and schema health.
- The final PostgreSQL and recovery regression run passed all 112 cases in 373.16 seconds. It covers the exact cutoff, future clocks, missing or mismatched human closure evidence, holds, reopening, tenant and role isolation, earlier policy and hold preservation, audit-only downgrade refusal, and earlier retention classes and recovery formats.
- All six selected desktop and mobile browser tests passed in 1.3 minutes on isolated schema0028. They cover existing Settings consent, scope and competing changes, and the live-shaped hold workflow and accessibility.
- Ruff lint and formatting and strict mypy across 174 Python sources passed. The offline API wheel and source distribution built. Prettier, web lint, all 347 client cases and the production Next.js build passed. Generated OpenAPI and browser artifacts verify all 94 checked operations. The production web build used Node 24.22.2 and pnpm 10.33.4.
- The secret scan reported zero findings across 19 handwritten paths and the changed lines of five generated contract files. The shared developer API and dashboard returned HTTP 200 on schema0027.

## Next

MG-066 continues with the approval, evidence preservation and retirement receipt for closed cases. Test per-kind eligibility under concurrency, intact deterministic correlation and same-episode recovery, original positive evidence, hold integrity, guarded mutation and exact restore coverage. Then expose the complete workflow in the application and rehearse migration before promotion. The developer demo runs schema0027. Managed off-host recovery under MG-067/103 and broader release acceptance remain open.
