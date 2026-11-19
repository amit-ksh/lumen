# Checkpoint 147 - Personal saved-filter retention controls

[MG-066 and MG-097](22-issue-backlog.md) · [NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

Open **Saved filter retention** beside Saved filters in Alerts, Incidents or Network events. All authorized owners can edit their own period. Viewers use Alerts and Incidents. Analysts and administrators can also open Network events. The period starts disabled. The page reads the owner's policy and preview together and checks that owner, tenant and revision agree.

Changing the period updates eligibility. Cleanup has separate consent and affects up to 100 of the current owner's accessible filters, based on the last saved time. The review shows the preview count and cutoff, role scope, policy version and approval reference. The server recalculates the actual count and cutoff. The receipt records both. The current filter lists refresh after a matching receipt is read.

If a response is lost, the browser keeps the original approval in memory while the account stays active. The owner can check its receipt, explicitly review the same reference if the policy still matches, or check and clear an obsolete approval after a newer policy version prevents it from executing. A recorded reference can be looked up after reload. Each cleanup request follows explicit consent. Tenant and owner checks cover the preview, policy, approval acknowledgement and historical receipt.

## Verification

- All 42 isolated PostgreSQL-backed desktop and mobile browser cases passed in 2.8m. The suite covers owner consent, keyboard close and receipt focus, cross-view reconciliation, policy disable with receipt preserved, owner isolation and the existing tenant administrator flows.
- The mobile approval dialog groups short facts in two columns and keeps the essential consent and approval controls on screen. Desktop and mobile Axe checks and viewport assertions passed. The combined run exposed a receipt focus race. The corrected component moves focus after the receipt finishes loading.
- All six owner browser cases passed again against the production-built source in 39.4s. All four HTML reference checks passed in 18.7s using a distinct browser output directory.
- All 82 PostgreSQL lab, API and recovery cases and 347 client cases passed. Scoped Prettier, Ruff, web lint, strict Python typing and all 90 generated browser contracts passed their checks. The pinned Node 24.22.2 production web build succeeded.
- The local secret scan reported zero findings across the 19 changed files. The developer API and web dashboard returned HTTP 200 on schema0025.

## Next

For MG-066, rehearse the additive schema0026 upgrade and rollback against a protected clone before changing the shared developer deployment. The developer app still uses schema0025. Managed recovery, the other entity classes and the remaining release gates stay open.
