# Checkpoint 207 - Record exact identity retention consent

[MG-066](22-issue-backlog.md) | [FR-008/009/014/019 and NFR-011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Exact identity review](206-identity-retention-review-binding.md)

An administrator can record consent for the exact reviewed, aged identity through the retention HTTP API. The write transaction checks the current policy and fingerprint under the tenant writer lock. It appends one minimized audit entry and one typed receipt. The same administrator and operation recover that receipt after a retry. A different intent or a second approval of the same review is rejected. Receipt reads verify the exact audit binding.

An archived device remains protected while retained event evidence or a baseline peer, network alert or network investigation refers to it. The event scope includes direct device identity, retained ambiguous candidates, and possible omitted candidates in a truncated list. In the truncated case the original declared mapping interval, segment and observed origin determine the conservative pin.

A completed source must be replay fenced, retain its completion and final clock, and be free of batch, event and evaluation work. Its ordinary purge must be finished or its positive erasure journal must verify completion. The device and source identity roots, original policy, audit history and replay fences are retained. This is consent for a reviewed scope. Physical erasure requires its own preview, protection checks and release evidence.

Migration 0042 binds each receipt to the same-tenant identity, exact policy duration, administrator and matching audit record. Rollback refuses an approval row or matching audit history. The shared demo stays on schema 0030.

## Verification

- The first HTTP assertion failed as expected with 404 before the approval route existed. The test database had initially been stopped. The isolated Compose test service was restarted and confirmed on PostgreSQL 18.7 before running the regression.
- Thirteen warning-strict PostgreSQL cases passed in 92.33 seconds across exact review, policy, ownership, timing, device and ordinary source consent, guarded rollback and receipt integrity. Two additional PostgreSQL cases passed in 22.24 seconds for recorded and truncated ambiguous identities.
- The real wire matrix passed in 31.66 seconds across all 110 browser operations, including the new approval and receipt responses and the closed identity audit metadata shape.
- The pinned TypeScript client passed all 366 tests. Python lint and formatting passed on 339 files before the additional ambiguous-evidence and positive-source tests, and strict typing passed on 191 sources.

- Both completed source paths were exercised. The positive-evidence API case passed in 47.78 seconds, including refusal before erasure and approval after the verified twelve-phase journal.
- After integrating recovery, the final warning-strict identity, positive-evidence and record suite passed 95 cases in 118.68 seconds. Ruff lint and formatting passed across 343 files, and strict typing passed across 192 source files. Both pinned offline API distributions contained 12 exact changed modules. The source distribution also contained the exact migration.
- Pinned browser lint, formatting, OpenAPI and generated client parity and the production build passed. The existing nested pnpm launcher emits its embedded Node 22 warning. The direct project tool check reported Node 24.22.2 and pnpm 10.33.4.

- All 22 desktop and mobile audit and identity-policy cases passed in 2.7 minutes with owned cleanup. The proxy logged one transient connection reset before the mobile cases. The browser run completed with no failed cases.
- The shared synthetic demo restarted on its approved main 73d00b4 and schema 0030. All 13 service checks passed and the worker reported zero failed jobs. This checkpoint did not promote the branch migration.
- The final staged authored-file scan, Markdown link checks and whitespace checks passed. The generated OpenAPI and browser output matched the pinned generators.

## Next work

The separately rehearsed [identity approval recovery](208-identity-approval-recovery.md) verifies direct and portable format 14 coverage and two encrypted PostgreSQL archives. Connect administrator review, consent and receipt readback in the dashboard. Continue bounded removal that retains stable references, then the audit lifecycle and managed recovery under MG-066/067/103. Protected shared promotion remains a separate approval.
