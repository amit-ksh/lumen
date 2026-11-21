# Checkpoint 160 - Investigation retirement in the administrator dashboard

[MG-066](22-issue-backlog.md) · [FR-016/018 and NFR-009/011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

## What an administrator can test

On the schema 0030 branch, Settings displays the current period for closed investigations and its policy version. Changing that field requires a reviewed rationale and explicit policy approval. Other retention periods keep their approved values.

In Incidents, open a manual, network or sensor investigation and choose **Review investigation retirement**. Review the human closure time, retention age basis, case version, policy version and hold revision. An active hold blocks approval. For an eligible case the dialog starts at its heading, describes permanent removal and lists the original identifiers. Consent starts unchecked. The full case detail closes before retirement. After submission the review holds only structural identifiers for receipt reconciliation.

A lost response leads to a read of the original receipt. When no receipt exists and the current review still matches, **Review exact retry** requires fresh consent to the same operation and reviewed facts. A change to those facts invalidates that retry. The receipt identifies the original administrator, target, decision time, period and versions. In Settings, **Find a retirement receipt** accepts the type, case UUID and operation UUID even after normal case lookup returns 404. Recently submitted references belong to the signed-in account and session. Manual lookup also works with references saved independently. [Operator walkthrough](e2e-testing-guide.md#investigation-holds) · [API and receipt contract](159-investigation-retirement-api.md)

## Verification

The end-user browser scenario sets a one-day period through Settings and reviews an already closed synthetic case. It cancels the first dialog, interrupts an undelivered POST, approves an identical retry, then loses the response after PostgreSQL commits. The dashboard retrieves the original receipt, the typed Settings lookup returns it again, and the retired case returns 404. The hold regression also covers blocked review for an active hold and analyst and viewer denial.

The first desktop run reached a committed receipt but timed out on an exact label-text query for the investigation-type select. The accessibility tree exposed it as a named combobox, which the corrected test uses. The first mobile run stopped at the application error boundary. The next combined run passed all 34 connected desktop and mobile retention, hold and saved-filter cases in 5.2 minutes. Visual inspection showed the first mobile dialog opened scrolled to its checkbox. The subsequent change places initial focus at its title. The receipt focus flag uses a ref to avoid a second state update while rendering the result.

All 351 client tests passed, including policy isolation, typed target, exact clock comparisons and actor/version mismatches. Web lint and type checking passed. Ruff passed and reported 584 files formatted. Strict mypy found no issues in 177 sources. The OpenAPI export and all 96 generated browser operations matched. All four reference mockup tests passed in 53.4 seconds on the branch copy. They verified both new archive panels, icon sizes and accessibility.

On the final dialog design, desktop and mobile both passed the connected journey. A same-schema repeat attempted to select the already retired fixture on each viewport and timed out. Run this destructive scenario in a fresh harness for each repetition. The documented fresh-schema command passed both final browser journeys in 1.1 minutes, including Axe on the confirmation dialog, receipt and Settings views. All 15 PostgreSQL approval and recovery regressions passed in 191.26 seconds. The pinned Node 24.22.2 and pnpm 10.33.4 production build passed, including strict Next.js type checking and all four static pages. Project-wide Prettier passed.

The staged whitespace check passed, 32 changed local Markdown links resolved, and a local secret scan found zero findings across all 22 checkpoint paths. Git lists 861 tracked paths. The generated repository inventory still lists 858. Automatic approval review rejected a direct rewrite of that file under the repository rule for generated files. An inventory generator was not found in the project.

## Next

MG-066 requires an encrypted backup, an independently restored synthetic clone, upgrade and rollback checks, and a verified promotion before this workflow is available on the shared schema 0027 developer demo. Additional retention classes, managed disaster recovery (MG-067/103) and release acceptance remain open. [Retention lifecycle plan](mg066-retention-plan.md) · [Roadmap](28-implementation-roadmap.md)
