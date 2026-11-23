# Checkpoint 194 - Bind an exact configuration retention review

[MG-066](22-issue-backlog.md) | [FR-008/009/014/019 and NFR-011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Configuration timing](193-configuration-retention-timing.md)

The administrator revision review returns a versioned SHA-256 fingerprint once a higher version takes effect and the enabled period has a verified age basis. The review withholds the fingerprint when it finds retained events, directly stored identity candidates, truncated candidate evidence, registered source overlap or a packaged fixture that can register against the historical selection window. The API sends the fingerprint and its existing summary. Raw catalogue, policy and dependent rows remain in the service.

The fingerprint binds the exact tenant, revision, parent, device and segment. It covers the owned mapping publication or the baseline publication and every bounded peer and service entry. It also binds the effective successor, parent version, archive clock, policy revision and UTC retention deadline. Catalogue identity includes the full sorted set of reviewed fixture identities, original timestamp ranges and content and manifest hashes. Changing catalogue order or repeating the same review past its deadline preserves the fingerprint. A changed policy, new publication, changed configuration entry or different catalogue input requires a fresh review.

The policy, successor, device and dependency flags come from the same PostgreSQL statement. The existing authenticated tenant lock covers the subsequent read of immutable publication contents. A missing baseline entry prevents the fingerprint. The exposed dates and dependency descriptions still come from the scoped review, and the client refuses a fingerprint that contradicts them. This read uses schema 0038 and grants no authorization.

## Verification

- The first PostgreSQL run reached the review and failed on the missing fingerprint. All 13 warning-strict PostgreSQL cases passed in 99.12 seconds, including real wire checks for 102 browser operations. The final targeted run passed in 7.00 seconds. It verifies stability across the deadline, changed baseline and mapping facts with the same public summary, unchanged catalogue ordering, changed catalogue content, an independent policy revision and a higher publication. It also verifies refusal of a missing baseline peer and withholding the fingerprint when a fixture can register inside the original window.
- All six connected desktop and mobile cases passed. Both viewports rejected a wrong parent and a well-formed fingerprint contradicting the disabled review, then accepted the live response after retry. The configuration policy journey still supports explicit approval and disablement. Axe, keyboard and viewport checks passed and the harness cleaned its owned resources.
- All 360 client tests, dashboard lint and formatting, Python lint and formatting for 374 files, and strict types for 184 source files passed. OpenAPI and 102 generated browser operations are current. The production build used Node 24.22.2, pnpm 10.33.4 and Next.js 16.4.5. Both offline API distributions match the changed runtime module.
- The staged scan covered 17 paths and 150 added generated lines. It found zero secrets and verified all 14 local Markdown links. Staged whitespace checks passed.

## Next MG-066 increment

Require explicit administrator consent with the exact fingerprint and current policy version. Recompute the review under the tenant writer lock and require elapsed time and an unchanged binding. Persist the original approval and a receipt with typed scope and minimized audit. Before removal, preserve publication order and original source-time selection, verify direct and portable recovery, and re-evaluate dependencies and the catalogue. Inventory identity, source identity, audit lifecycle, managed recovery and protected promotion remain open.
