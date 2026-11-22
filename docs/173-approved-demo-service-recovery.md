# Checkpoint 173 - Restored approved developer services

[MG-005/098](22-issue-backlog.md) Â· [NFR-001/005/007/009/011](02-requirements-and-acceptance.md) Â· [Approved promotion](164-investigation-retirement-local-promotion.md) Â· [Qualified volume upgrade](172-volume-upgrade-rehearsal.md)

## Scope and actual recovery

The shared PostgreSQL service was healthy, but API port 8000, dashboard port 3001 and the continuous worker were stopped. The shared repository was clean on main at 73d00b4, with the approved implementation 33b50b4 and schema 0030. The separate volume branch was clean at f2d22f8. The shared revision is an ancestor of that candidate, and dependency manifests/lockfiles have no changes.

Verify both application ports are free and the developer virtual environment imports its own API with expected schema 0030. Restart the existing API, dashboard and worker using the existing sanitized child environment and pinned Node runtime. Bind HTTP only to 127.0.0.1, suppress API access logs, and keep external AI disabled. This performs no migration, Git update, reseed, credential change or business approval.

The first readiness probe passed twelve checks and missed the dashboard during cold compilation. After the first page compiled, all thirteen existing doctor --services checks passed. The worker reported idle_supported, zero failed work, no outstanding supported work and its four existing rules. The resumed API and dashboard are on loopback 8000 and 3001.

## Browser and audit verification

The final existing role journey passed in 132.16 seconds. All three roles signed in and out on desktop and mobile. All eighteen typed case views loaded, six administrator hold/retirement reviews passed, two Settings policy/receipt reviews passed and twelve non-administrator scope checks passed. Keyboard dismissal restored focus, every checked view fit its viewport and Axe found zero violations. The hold icon was 36 px; retirement and policy icons were 40 px. The browser blocked business mutations and observed zero attempts.

Three earlier browser attempts failed late. The first two reported assertion failures without HTTP diagnostics. The third captured HTTP 429 on retention-policy, settings and retention-candidates during mobile administrator review. The unchanged production read budgets apply to both device profiles using the same accounts. The final run placed one normal 61-second window between desktop and mobile, retained all functional assertions and additionally required zero rate-limited page reads. No rate bucket was cleared, limit raised, production code changed or failure hidden.

Direct and portable version 7 recovery checks verified audit continuity around the browser run. Investigation retirement remained disabled with zero retirements, hold revisions and active holds. The shared checkout remained unchanged. Ignored one-off verification copies reuse the checkpoint164 browser/recovery assertions; Python lint/format and JavaScript syntax checks pass. Aggregate evidence is in artifacts/checkpoint173-browser-run.json in the branch and checkpoint173 service, doctor and live-browser reports in the developer artifacts directory. Private passwords are passed only through child stdin; no credentials or input values enter reports.

## Concrete protected volume promotion

The reviewed application candidate is f2d22f8 on codex/mg098-volume. Its code has the checkpoint165 through170 API, worker, UI, replay and forwarder evidence, encrypted recovery in checkpoint171 and combined schema 0030-to-0032 qualification in checkpoint172. Complete promotion as one protected increment:

1. Recheck the expected clean source revision, pinned database/container/volume, private configuration fingerprints and exact owned service process trees. Preserve unrelated listeners, containers, volumes and any user work.
2. Quiesce only these developer services. Create a fresh consistent DPAPI-encrypted logical backup and verify exact restoration into a newly owned test database before migrating.
3. Upgrade the shared database transactionally through 0031 and 0032. Recheck every original table/column, indexes, sequences, catalog and unaffected constraints. Existing limits must all be null. Keep investigation retirement and external AI disabled.
4. Fast-forward main to the qualified candidate. Restart API, dashboard and worker from that checkout, confirm the schema 0032 readiness boundary and supported NET-004 registration, and run all thirteen doctor checks.
5. Verify live desktop/mobile roles, exact disabled volume-policy display, cancelled administrator approval and non-administrator denial without business changes. Recheck audit/recovery and record a checkpoint commit.
6. If startup fails before any limit history or volume work exists, use the rehearsed empty rollback with exact comparison. Any approved limit history or volume work must refuse rollback and require the explicit recovery decision; never force-delete it.

This proposal is prepared and reviewable. It is not a record of shared volume promotion. The prior explicit approval covered implementation 33b50b4 and schema 0030. The source remains on that approved version while the next promotion is resolved.

The six-path staged documentation scan found zero secrets and nine local links resolved. The additional three-path ignored verification/evidence scan also found zero secrets. Staged whitespace checks passed.

## Remaining work

MG-098 still needs the protected shared promotion and retained passive identity/provider gates. Continue independent volume capacity/resilience acceptance under MG-098/099 and the remaining MG-066/067/103 lifecycle/recovery work. This restart repeats live acceptance for the approved version only; it does not repeat the broad build, backend, native Zeek, capacity or dependency/image gates or claim full application completion.
