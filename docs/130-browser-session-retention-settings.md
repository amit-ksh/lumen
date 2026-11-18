# Checkpoint 130 - Browser session retention in Settings

[MG-066](22-issue-backlog.md) and [NFR-011](02-requirements-and-acceptance.md). This increment connects the [session retention API](129-browser-session-retention.md) to the light Settings workspace. It uses the existing [retention policy revision](adr/ADR-0045-source-retention-state.md), dialogs and Hugeicons.

## Administrator walkthrough

1. In an isolated synthetic lab on schema0023, sign in as an administrator and open **Settings → Browser session retention**. The default period is disabled.
2. Choose **Edit browser-session policy**, enable the class, and enter the retention duration and a rationale. Review and explicitly approve the change. The completed-source duration retains its own value. Either change advances the shared policy revision.
3. Read **Eligible in next batch** and the server cutoff. **Refresh session preview** rereads the period and eligible count. An empty or stale preview closes the approval path until the policy and preview agree.
4. Choose **Review session cleanup**. Note the approval reference and confirm permanent removal for one batch. The server checks eligibility again and removes at most 100 expired browser sessions. The receipt shows the actual cutoff, count, timestamp, and administrator.
5. An unconfirmed response leads to a read by the original reference. While that reference remains unresolved, another batch is unavailable in the current authenticated app. After a missing receipt, explicitly reviewing the same reference resends the original operation and version. If a newer version supersedes the review, a fresh missing-receipt check clears it. This keeps a delayed response or retry from applying an extra batch.
6. After a full reload, open **Find a cleanup receipt** and enter the original reference. This performs a tenant-scoped read. A missing receipt may still be unresolved, so check the same reference again before approving another batch.

The current application retains the pending reference in its authenticated in-memory cache across Settings navigation. Receipt lookup after a full reload uses the reference displayed during approval. Neither path persists browser credentials. Viewer and analyst roles lack Settings authority.

The active HTML mockup shows the disabled state and bounded approval description as an example. The real workflow runs through the versioned API.

## Verification

- The real browser lab passed 30 desktop and mobile cases in 3.3 minutes
  across `tests/app/retention.spec.ts` and `tests/app/settings.spec.ts`.
  It exercised administrator and viewer boundaries, session-only policy
  edits, a dropped request, explicit replay of the same approval, a dropped
  committed response, read-only receipt lookup after reload, keyboard
  focus, Axe and viewport overflow. The lab removed its owned resources.
- PostgreSQL tests `test_session_retention.py` and `test_workspace_settings.py`
  passed all 46 cases in 195.50 seconds. All 344 typed client checks,
  repository mypy, Ruff, web lint and TypeScript passed.
- The generated OpenAPI and client contracts matched all 79 operations.
  The active mockup synchronized with 14 local Hugeicons and the local
  font. The optimized Next.js production build completed.
- The shared developer API readiness and dashboard both returned HTTP 200.
  All removal tests ran in isolated synthetic schemas.
- The four standalone mockup cases passed on desktop and mobile, including
  the disabled preview, 40-pixel Hugeicon, Axe and narrow layout. The first
  attempt found port 3000 occupied. The completed run used a temporary
  server on an available loopback port.
- The full browser lab logged one mobile workspace-context proxy reset.
  A fresh rerun passed both mobile retention cases in 41.8 seconds without
  the reset and cleaned its owned resources. The reset's cause is unverified.
- The checkpoint scan found zero secret candidates across the 19 changed
  files. The wider scan from checkpoint129 also completed with zero
  candidates across 786 files.

## Next

[Checkpoint131](131-browser-session-receipt-recovery.md) verifies receipt recovery. Rehearse coordinated schema, API and web promotion next. MG-066 still includes revoked sensor credentials, heartbeats, rate buckets, derived evidence, closed investigations, historical configuration, saved predicates and audit lifecycle. MG-067/103 managed recovery and the remaining integration and release gates stay open.
