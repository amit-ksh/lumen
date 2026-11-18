# Checkpoint 139 - Expired authentication rate buckets

[MG-066](22-issue-backlog.md), [NFR-011](02-requirements-and-acceptance.md) and [ADR-0012](adr/ADR-0012-browser-authentication-and-session-lifecycle.md). Successful and failed authentication attempts use committed HMAC-keyed global control state. The existing request path considered expiry while handling another request. This left expired state stored indefinitely on an idle deployment.

## Cleanup and authority

The existing bounded worker now reclaims at most 100 buckets per tenant-page call, including an empty page. It performs the cleanup after checking the database revision. Count reporting uses `expired_rate_buckets` independently of detection action counts. The request path also prunes at most 100 rows after its sorted budget upserts.

Eligibility requires expiry strictly before the supplied server time and a fully elapsed 60-second rate window. The selector orders by expiry and hashed key, locks selected rows and skips rows another transaction holds. New budget uses update the stored expiry monotonically, so a request carrying an earlier server timestamp cannot shorten expiry committed by a later timestamp. The stored expiry horizon remains 15 minutes. No endpoint or tenant policy is introduced for global HMAC keys. Neither cleanup path emits keys or request details. Browser sessions, authentication evidence and tenant audit chains have separate lifecycles.

## Heartbeat follow-up

Heartbeat retention requires a distinct tenant-admin policy and operation. Every accepted heartbeat is a primary row for at least a visibility job and timer. SYS-001 uses immutable sequence and server receipt/predecessor timestamps, and an episode binds specific basis and recovery rows. The latest receipt supplies registry diagnostics. The replay path compares the original request hash and returns the original timestamp or a conflict for changed facts.

Clear only expired historical diagnostic fields on eligible receipts. Keep the current receipt and receipts needed by an open interval, unfinished or failed jobs and retained episode evidence. Keep the heartbeat row, key, request hash, identity/credential linkage, sequence and timestamps for every receipt. Plan eligibility under the tenant writer lock with ordered sensor locks and check for both a completed job for the receipt and the completed successor job where it serves as the basis. Require its old timer to be terminal. Preserve current diagnostics and enforce that a marker and cleared diagnostic fields agree. No erased diagnostic value should be replaced with a synthetic report. The policy starts disabled. An approved bounded operation needs atomic receipt and audit, exact-marker recovery verification, guarded downgrade and tests for replay, rotations, preserved SYS-001 intervals, roles and commit failures before promotion.

## Verification

- The initial PostgreSQL test saw three real login buckets remain after their expiry during an idle worker traversal. The corrected focused run passed all three cases in 4.81 seconds, including expiry equality, 100-row bounds, a locked expired row, a current window and older request timing.
- Ruff, mypy across 170 source files and the 82-operation checked OpenAPI and browser contracts passed. The API wheel and source archive built offline with pinned uv 0.13.7. The generic Python build frontend was unavailable in this environment.
- The broader PostgreSQL regression passed all 126 cases in 266.52 seconds with `--require-postgres`. It covered login and authorization boundaries, rate retention, detection, SYS-001 and source retention.
- A real `--follow` worker process with no API traffic reported one erased bucket and preserved the active bucket with its attempt count. The owned PostgreSQL case passed in 8.73 seconds and stopped its test process. The offline wheel contained the exact checked source for both changed modules.
- Shared developer API readiness and the dashboard returned HTTP 200 on schema0024. This checkpoint changes server maintenance only and used the browser contract check without rerunning the browser suite.

## Next

MG-066 continues with [heartbeat diagnostic retention](140-heartbeat-diagnostic-retention.md), exact recovery verification, Settings and coordinated promotion. The shared developer runtime on schema0024 still uses the request-triggered rate-bucket cleanup. MG-067/103 managed recovery and broader integration and release gates remain open.
