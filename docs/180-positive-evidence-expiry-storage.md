# Checkpoint 180 - Durable positive-evidence approval scope

[MG-066](22-issue-backlog.md) | [FR-012/018/019 and NFR-011](02-requirements-and-acceptance.md) | [ADR-0045](adr/ADR-0045-source-retention-state.md)

Schema `0034_positive_evidence_expiry` adds the positive-evidence approval and its source and retired network investigation members. Each approval records the reviewed component digest, exact policy revision and period, approving user, reviewed cutoff, and bounded counts. A foreign key binds the exact tenant, actor, operation and type of the retained approval audit event. PostgreSQL rejects early, invented, or infinite approval times.

The chosen review source must belong to that same approval by commit. Each source can belong to one positive-evidence approval and keeps a foreign key to its exact original completion. Each case can belong to one approval and keeps its typed network retirement reference. The approval and source member may be inserted together inside one transaction. The service that writes these records must still compare the exact component and current permissions under the tenant writer lock.

Empty rollback preserves existing policy and investigation history. Downgrade locks the audit table before checking core expiry records and existing audit markers. This prevents concurrent or partially recorded approval history from disappearing during rollback. The current direct verifier and portable formats 1 through 8 refuse snapshots containing a positive-evidence approval or its audit marker. Empty expiry tables preserve the existing recovery formats. No new approval or deletion endpoint is registered in this increment.

## Verification

- The initial regression first identified a missing imported fixture and then confirmed that the three approval tables were absent on schema 0033. All 11 focused PostgreSQL storage and policy cases passed after implementing the migration. The final wider run passed all 49 storage, timing, historical recovery and real browser-wire cases in 275.01 seconds on isolated PostgreSQL 18.7. It includes exact-cutoff acceptance, infinite and early timestamp rejection, same-tenant wrong completion rejection, duplicate source/case refusal, and atomic downgrade refusal with an open approval transaction. The empty rollback and re-upgrade retained the prior policy and investigation rows and passed Alembic metadata comparison.
- Exact rollback and the established direct and portable recovery paths refused stored approvals and audit-only markers, including malformed action/type pairs. Existing format 8 recovery remains usable when positive approval history is absent.
- All four real desktop and mobile retention journeys passed on schema 0034 in 32.3 seconds. The harness cleaned its owned services. OpenAPI and all 97 browser operations are current. Python lint, formatting of 354 files, strict typing of 178 sources and the pinned Next.js production build passed. The API wheel and source archive match the three changed runtime modules and contain no private paths.
- The 13-path secret scan found zero findings and verified 15 local Markdown links. The approved shared demo at `73d00b4` returned HTTP 200 for the API and dashboard. No shared database migration or physical restore of positive expiry history was performed.

## Next MG-066 increment

Separate each completed expiry grouping from later valid detector work for the same observed bucket. Protect both the live worker lookup and historical recovery membership. Then add the typed administrator operation that recomputes the exact approved component, commits its minimized audit and member records, and fences the original sources and grouping in the same transaction. Keep source retry and retained reads consistent with those fences. Extend direct and portable recovery to prove the authorized scope and final absence before enabling bounded erasure.
