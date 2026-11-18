# Checkpoint 136 - Revoked sensor proof retention in Settings

[MG-066](22-issue-backlog.md) and [NFR-011](02-requirements-and-acceptance.md). The isolated schema0024 candidate connects the [credential retention API](134-revoked-sensor-proof-retention.md) and [recovery verifier](135-revoked-sensor-proof-recovery.md) to administrator Settings.

## Administrator walkthrough

1. In an isolated synthetic lab, open **Settings**, then **Revoked sensor proof retention**. The duration is disabled by default. Use **Edit sensor proof policy**, enter a whole number of days and an approval rationale, then review and explicitly approve that policy revision. The completed-source and browser-session policies retain their own durations.
2. Use **Refresh sensor proof preview** to check the revision, server cutoff and next batch size. Only a current enabled policy with eligible rows opens **Review sensor proof erasure**.
3. In the review, note the approval reference and confirm the permanent erasure of stored token hashes and key fingerprints for up to 100 revoked credentials. The server rechecks eligibility. The receipt records the actual count, cutoff, administrator and recording time. The credential IDs, active credentials, revocation history and linked evidence are preserved.
4. If a response is unconfirmed, choose **Refresh and review**. The app checks the original reference and blocks another batch while that approval is unresolved. Explicitly retry the same reference after verifying that the receipt is missing and the policy is still current. If the policy advanced, a fresh missing-receipt check allows clearing that review. Use **Find a proof erasure receipt** for a known reference after a reload.

Browser-session cleanup and credential proof erasure share the review interaction. Each has its own typed routes, authority-scoped reference and receipt checks. A receipt must match the expected class, tenant, actor, version, period and reviewed cutoff. Sub-millisecond cutoff and execution facts are checked. A new batch requires a new explicit approval.

The light Settings panel and static HTML reference use a 40px key Hugeicon. The shared developer demo remains on schema0023 until coordinated promotion.

## Verification

- The 344-case typed client suite passed. The fixture checks preserve policy independence, bind the expected receipt class and reject changed cutoff and execution instants at microsecond precision.
- All four standalone prototype desktop and mobile checks passed in 12.6 seconds, including the 40px icon, disabled state, Axe and viewport overflow. The checked prototype was served over private loopback using the synced local assets.
- Web lint, Prettier, Ruff, mypy across 170 files, OpenAPI and 82-operation browser contract checks passed. The Next.js production build passed under Node 24.22.2.
- The initial 12-case browser run passed 11 cases. An overlapping production build removed local Next.js development output, interrupting the final mobile case. The runner now redacts authentication headers in Playwright transport call logs. The redaction regression test passed. Playwright can still show other test context, so keep its output and artifacts private.
- The sequential rerun passed all 32 desktop and mobile cases in 2.1 minutes across `tests/app/retention.spec.ts` and `tests/app/settings.spec.ts`. It covered role denial, competing policy edits, a dropped request, explicit review of the same reference, a dropped committed response, exactly one recorded batch, lookup after reload, keyboard focus, Axe and viewport overflow. The lab removed its owned resources.
- Shared developer API readiness and the web page returned HTTP 200.

## Next

[Checkpoint137](137-schema0024-cutover-rehearsal.md) verified the owned restore and migration rehearsal. Coordinated schema0024 promotion is next. Heartbeats, rate buckets and other lifecycle classes remain required. MG-067/103 managed recovery and broader integration and release gates remain open.
