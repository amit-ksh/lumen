# Checkpoint 197 - Configuration retention approval in revision history

[MG-066](22-issue-backlog.md) | [FR-018/019 and NFR-011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Verified recovery](196-configuration-approval-recovery.md)

An administrator can open a superseded mapping or baseline in Devices, review the exact publication and policy, and explicitly confirm a retention decision. The dashboard shows the revision and operation identifiers, policy version, retention period and UTC deadline. It displays the existing dependency review before offering approval. The action is available for an elapsed and unpinned revision with a current fingerprint. Historical configuration remains available after consent.

The API returns receipt references for the exact current review and the latest recorded approval in the same tenant and publication scope. The latest reference is ordered by the tenant audit sequence so equal approval timestamps remain unambiguous. The browser verifies receipt identity, publication and scope. It uses the attempted operation to determine the outcome of an interrupted response without repeating the submission. Reopening history after reload retrieves the persisted receipt. A policy change can leave a previous receipt in history and expose a new eligible review.

## Verification

- The first PostgreSQL regression reproduced missing receipt discovery. All 15 final approval, dependency and connected wire checks passed in 87.94 seconds. They cover both kinds of revision, matching and latest discovery, authoritative receipt reads and equal-time approval ordering. Generated OpenAPI and all 104 browser operations are current.
- The first six-case browser run passed four viewer and dependency review cases. Both approval cases completed consent, response-loss recovery and reload before Axe reported duplicate receipt landmarks. The final six-case run passed in 1.0 minute, with zero retries and owned resources cleaned. Both viewports cover unchecked consent, keyboard entry and focus return, the normal baseline response, verified mapping recovery with a single POST, discovery after reload, Axe and horizontal width.
- All 363 typed client cases passed. Pinned format, lint and production build passed. Python lint and formatting passed across 379 files and strict mypy passed across 186 sources. Both offline API packages contain byte-identical copies of the two changed runtime modules.

## Next MG-066 increment

Design and verify bounded configuration removal that preserves publication order, selector continuity, replay eligibility, linked evidence and restore lineage. Inventory and source identity, audit lifecycle, managed recovery and the protected shared demo promotion remain open. This checkpoint uses isolated schema 0039 and requires no schema migration.
