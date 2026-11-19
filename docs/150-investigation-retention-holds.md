# Checkpoint 150 - Investigation holds and closure clock

[MG-066 and MG-067](22-issue-backlog.md) · [FR-016, FR-018 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

Schema `0027_investigation_holds` adds an independent hold revision for manual, network and sensor investigations in the isolated worktree. Composite tenant, kind and investigation keys bind the case. The actor, immutable operation reference, hold decision, reviewed case version and server change time are retained with minimized audit. The existing investigation status, notes, evidence, and operation history keep their current semantics.

## Authority and timing

- Administrator GET `/api/v1/incidents/{incident_id}/retention-hold?kind=manual` returns the hold revision and current investigation version. Use `network` or `sensor` for those kinds. Version 0 means the case has no recorded hold history.
- PATCH the same resource with `operation_id`, `expected_hold_version`, `expected_investigation_version` and `held`. Current browser authority, Origin and CSRF are required. A stale revision conflicts. An exact retry by the approving administrator returns the original receipt even after reopening or release. A new approval of the current hold state conflicts without adding a revision.
- GET `/api/v1/incidents/{incident_id}/retention-hold/operations/{operation_id}?kind=manual` reads the exact receipt through the same tenant and typed case scope.
- A hold survives reopening and remains effective until explicit release. Review reports the human resolution time and the applicable age basis. An open, under-review or held case has no age basis. For an unheld resolved case, the clock begins at the latest of resolution, the last recorded case update and the last hold release.
- Holds and their audit entries commit in the same transaction. Recovery and downgrade refuse recorded hold history, including hold audit with a missing row. The shared developer deployment remains on schema0026 while exact hold recovery is implemented.

## Verification

- The nine closure, reopen and evidence-pin prerequisite cases passed in 51.86 seconds against schema0026.
- All eight focused PostgreSQL cases passed in 32.16 seconds. They cover three investigation kinds, stale and backward clocks, exact concurrent retry, tenant and role denial, immediate audit and deferred commit rollback, exact early downgrade, and the recovery refusal when only the hold audit survives.
- All 164 native workflow, read, migration, recovery record and CLI regression cases passed in 763.41 seconds. The initial native run caught missing ORM receipt validation and the rollback test's incorrect status expectation. The final run verifies the typed response and the existing HTTP 409 integrity rejection.
- Six existing desktop and mobile investigation workflow and accessibility checks passed on schema0027 in the clean rerun. The earlier parallel run received HTTP 503 during one test-account creation before the workflow under test. The rerun passed that case on both device profiles.
- All 347 client tests, web lint, Ruff and strict mypy across 173 sources passed. OpenAPI and the generated browser contract matched all 93 operations. The offline API wheel and source distribution and pinned Node 24.22.2 production web build succeeded.
- The local secret scan reported zero findings across 19 handwritten paths and five generated contract diffs. The developer API readiness and dashboard returned HTTP 200 on schema0026.

## Next

For MG-066, implement direct restore comparison and portable version 6 for exact hold history. Bind each revision to the tenant, typed case, reviewed investigation version, operation and audit actor. Verify a contiguous hold sequence that starts active and alternates on each decision. Check the server clock and reject missing or substituted history even when aggregate counts match. Earlier portable records require a complete matching audit and zero hold history. Rehearse an offline-reference restore that rejects the pre-hold backup and verifies the active hold and a later explicit release at their respective recovery points.

Then add the administrator review and hold workflow. Implement the separate approved investigation expiry policy after the history and evidence graph review. Managed recovery under MG-067/103, remaining entity lifecycles and broader release acceptance stay open.
