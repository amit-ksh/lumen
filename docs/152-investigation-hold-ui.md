# Checkpoint 152 - Administrator investigation hold review

[MG-066](22-issue-backlog.md) · [FR-016, FR-018 and NFR-011](02-requirements-and-acceptance.md) · [ADR-0045](adr/ADR-0045-source-retention-state.md)

Administrators can review holds for manual, network and sensor investigations on isolated schema0027. Open an investigation under Incidents and find Investigation retention hold below the human investigation state. The section shows the current hold revision, human resolution time, retention age basis, latest hold time and operation reference. An active hold takes precedence over the age basis. A resolved case can show an age basis following explicit release.

Choose Review place hold or Review release hold. The dialog identifies the case, the reviewed investigation version, the expected hold revision and the operation reference. Select the approval checkbox and submit the named decision. A conflict requires current case review and fresh approval. The operation receipt identifies the approved decision, actor, time and versions.

If the response is lost, close the dialog and check the original reference. A verified receipt completes the decision. If the receipt is absent and the reviewed versions still match, a new consent can retry the identical operation reference and body. An obsolete approval can be cleared after reviewing the current version. The same signed-in authority retains its unresolved reference when navigating between panels. For a fresh browser session, use the original reference in the typed case's receipt lookup.

Analysts and viewers can use their existing investigation workflows. The administrator hold endpoints continue to enforce role and tenant scope.

## Verification

- The initial desktop test reached the real investigation and found the hold panel absent. The implemented final layout passed 16 cases in the combined PostgreSQL-backed browser run. This covers placement and release with consent, exact retry after a request is lost before delivery, concurrent case revision rejection, all three investigation kinds, role restrictions, keyboard focus, accessibility, and existing investigation and cross-tab sign-out workflows.
- The combined run also exercised loss after a committed write and an unavailable first receipt. An exact raw request count included a cancelled read during the development remount. A subsequent mobile run lost access to the response body after frame disposal. The test now captures the original scoped response before delivery and asserts its receipt and the single write. Both repeats per viewport passed, four in 31.3 seconds. The case moves away while unresolved and reconciles on return.
- Reviewed the final desktop and mobile hold panels and dialogs. The visual pass corrected action spacing, aligned the desktop lookup field and button, and grouped short facts in two mobile columns. Viewport, button spacing, Escape, receipt focus and Axe assertions passed. All four static HTML reference cases passed in 51.8 seconds.
- All 347 client tests, scoped Prettier and web lint passed. The API and generated browser contracts matched all 93 operations. A nested package-manager process emitted a Node version warning during the standard build. The final Next.js production build passed with the cached pnpm 10.33.4 CLI started directly by Node 24.22.2.
- The checkpoint secret scan reported zero findings across 15 files. The shared developer API and dashboard returned HTTP 200 on schema0026. The isolated verification applied schema0027.

Run the hold browser cases with `python -m scripts.app_e2e investigation-holds.spec.ts` using the disposable PostgreSQL test database described in the E2E guide. [E2E testing guide](e2e-testing-guide.md)

## Next

Rehearse protected schema0027 upgrade and recovery on an owned restore, then verify administrator hold review in the shared developer app. Investigation expiry remains a separate MG-066 policy and evidence graph. Managed recovery under MG-067/103 and broader release gates remain open.
