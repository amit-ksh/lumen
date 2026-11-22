# Checkpoint 186 - Authorize an exact positive-evidence erasure plan

[MG-066](22-issue-backlog.md) | [FR-012/014/018/019 and NFR-009/011](02-requirements-and-acceptance.md) | [ADR-0045](adr/ADR-0045-source-retention-state.md) | [Checkpoint185](185-positive-erasure-plan.md)

The internal administrator service requires explicit deletion consent and the reviewed plan digest. Under the existing tenant writer lock it verifies the approval lineage and complete retained graph again. The schema 0036 authorization binds the exact expiry, actor, operation, original retained hash, count and ordered hash of each of the 12 phases. The typed audit commits in the same transaction and exposes the minimized authorization hash. One expiry can have one authorization. An exact retry finds the original receipt, and a competing operation or changed digest fails closed.

Direct recovery verifies both the authority and the still-retained evidence. Portable format 10 carries each tenant's authorization count and digest. It refuses an older snapshot that lacks a recognized authorization even when the audit is a valid prefix. Records without an authorization keep the existing format 9 representation. The candidate needs format 10 coverage when an authorization exists. The existing positive-expiry proof continues to require the original rows. The bounded worker and its partial and completed proofs follow.

## Verification

- The initial test reproduced the missing authorization service. The resulting PostgreSQL flow created and recovered the exact receipt, rejected an older snapshot and kept format 9 for a snapshot captured before authorization.
- The real JSON wire gate validated all 99 browser operations and the minimized new audit event. Both fresh-model migration verification and preservation of the prior schema passed. The initial foundation check surfaced an outdated explicit table inventory. It now lists all 66 tables, including Alembic's version table, and retains the independent model-drift check.
- All 359 client cases passed. Strict Python typing of 181 sources, Ruff, Prettier, generator consistency and the pinned dashboard production build passed. Both offline API distributions match eight changed runtime modules. The source distribution includes the exact migration. Neither contains private paths.

- The final migration probe passed with both a tampered phase manifest and an audit event whose authorization was missing. Each state refused recovery, and both persisted and audit-only authorizations refused downgrade. The real desktop and mobile audit workspace journeys passed in 1.1 minutes and their disposable schema was removed.

- All 92 affected PostgreSQL and portable-record cases passed in 353.31 seconds. They include atomic rollback, strict consent, role and tenant negatives, competing authorization, the existing purge path and immediately prior recovery formats.
- The staged scanner found zero secrets across 25 paths and resolved 22 local links. The shared dashboard and API readiness at revision 73d00b4 both returned HTTP 200.

## Next checkpoint

Continue MG-066 with an audited, bounded execution journal that reconciles each committed deletion chunk and can verify all prior and surviving evidence across restore. Exercise partial failure, crash and retry on owned PostgreSQL data before connecting the execution lifecycle to Settings.
