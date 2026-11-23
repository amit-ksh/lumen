# Checkpoint 193 - Configure retention timing for superseded revisions

[MG-066](22-issue-backlog.md) | [FR-008/009/014/019 and NFR-011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Dependency review](192-configuration-retention-review.md)

An administrator can approve an optional period for baseline and mapping revisions from 1 to 3,650 days. The policy starts disabled, including on upgrade to schema 0038. The standard tenant-scoped policy approval requires a current version, CSRF protection and a rationale. The service creates the policy revision and its audit in one transaction. Changing a different period preserves this value. The new migration allows rollback before any configuration policy history. It locks and checks both policy and audit history before dropping the field.

The read-only revision review reads the latest policy and the successor boundary in the same PostgreSQL statement as the existing dependencies. A higher version must take effect before the clock starts. The earliest effective start of a higher version closes the selection window. At tied starts the review uses the later recorded successor. The clock starts at the latest of that effective start, the original publication, and the closing successor's publication. Periods are whole 24-hour UTC days. A declared end, retirement or a scheduled successor alone leaves the old row relevant to selection.

Settings records the period and the device history shows its version, state and exact deadline when available. Elapsed time leaves event references, truncated ambiguity and replay dependencies visible. The policy supplies the retention clock. Future removal requires separate approval. The worker and replay selectors have no new action.

## Verification

- The first real PostgreSQL regression reached the existing review endpoint and exposed the missing timing contract. The warning-strict PostgreSQL run passed 45 of 46 cases in 596.95 seconds, including both exact deadline boundaries, retained dependencies, policy authority and audit, the 0037 round trip and the 102-operation browser wire contract. The remaining historical schema 0020 fixture had omitted five later tables and three later columns from its expected projection. After correcting the projection, its exact schema, row and re-upgrade comparisons passed in 7.52 seconds.
- All six final connected desktop and mobile journeys passed in one minute with no retries. The new journey uses the keyboard to open policy approval, reads the new period and existing evidence in mapping history, and returns to disable it. Both viewports passed the Axe and overflow checks. The initial test pressed Enter while the edit control was temporarily disabled. The rerun waited for the control to become available. The harness cleaned its owned lab.
- All 360 typed client cases, Ruff lint and formatting for 374 files, strict mypy for 184 sources, dashboard lint and formatting, and the production build passed. The build used the pinned Node 24.22.2, pnpm 10.33.4 and Next.js 16.4.5. OpenAPI and all 102 browser operations are current. The light reference synchronized 17 Hugeicons.
- The offline API wheel and source archive both contain the exact five changed runtime modules. The source archive also includes the new migration. The package check used the cached Hatchling backend after the offline resolver failed to locate it.
- The staged review covered 30 paths, including 4,460 changed generated lines, and found zero secrets. All 15 added local Markdown links and staged whitespace checks passed.

## Next MG-066 increment

Bind a dedicated approval to the exact revision, current policy, publication and dependency facts. Preserve replay selection, the original scope and audit evidence in a durable representation, then verify direct and portable recovery before any physical removal. Inventory and source identities, audit lifecycle, MG-067/103 managed recovery and protected shared promotion remain open.
