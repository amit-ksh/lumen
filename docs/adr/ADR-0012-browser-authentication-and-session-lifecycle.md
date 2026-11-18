# ADR-0012: Browser authentication, session lifecycle and shared throttling

- Status: Accepted; current server implementation and local evidence in [checkpoint record](../33-authentication-and-access.md); deployment/browser integration pending
- Date: 2026-11-05
- Extends: ADR-0007 and ADR-0011
- Issues: MG-020/021/094; FR-018/019, NFR-002/004/005/006, TH-005/006/014/015

## Decision

Passwords use the pinned argon2-cffi Argon2id profile (64 MiB, three iterations, four lanes). Password input is bounded; unknown users use a dummy hash verification path. Verification checks encoded parameter bounds before expensive work and rehashes accepted legacy profiles when needed. No raw credential is stored or logged.

An opaque v1 session cookie contains a server-created tenant/session locator, 256 random bits and a domain-separated HMAC. The locator is never sufficient authority: verify its MAC before a tenant-scoped session lookup, then require the stored token HMAC, current user, active flag, user-version snapshot, expiry and revocation state. This avoids a scope-free query of tenant-owned session rows. It is not a JWT or a client-authoritative role/tenant claim. Session/CSRF/storage/throttle proofs use separate HMAC domains under the existing server session secret. Rotating that secret invalidates outstanding cookie proofs; key rollback requires explicit session invalidation.

Only the session token HMAC is persisted. Cookies are host-only, Path=/, HttpOnly, SameSite=Lax and Secure in deployed environments; Secure mode uses the `__Host-` prefix. Browser responses are no-store. A session-bound CSRF HMAC is returned by login/me and sent in `X-CSRF-Token` for cookie-auth mutations. Mutations and login require the exact configured browser Origin. No credential storage in localStorage, permissive CORS, query tokens or role/tenant overrides.

Sessions have a 30-minute default absolute lifetime. Explicit rotation creates a fresh secret/ID/CSRF proof, revokes the old session and retains its absolute expiry. Login always generates a fresh session and bounds active sessions per user. Logout revokes the current session. User role/active changes increment a version and revoke that user's sessions transactionally. Prevent removal of the last active admin. All current role and object checks are server-side; user responses omit password/session hashes.

## Concurrency, boundaries and controls

Authenticated requests lock the tenant audit head before current user/session rows: SHARE for protected reads, NO KEY UPDATE for mutations under [ADR-0036](ADR-0036-independent-worker-head-locks.md). Writers remain mutually exclusive; protected readers still exclude writers. Only conservative independent worker work may use KEY SHARE. Login and user mutations follow the same order. This keeps authorization, revocation, domain writes and audit in one transaction without cross-resource lock-order inversions. FastAPI function-scoped dependencies close/commit before sending the response; commit failures must produce no success cookie/body. Tests inject a failure at commit and verify rollback and safe failure responses.

Login throttling uses a separate committed PostgreSQL transaction so failed logins do not roll back counters. `auth_rate_buckets` is global infrastructure control state, not tenant-owned user data: keys are HMACs of fixed namespaces/peer or submitted credential routing labels, with no plaintext IP, username, tenant or credential. Atomic upserts provide per-account, direct-peer and total budgets across workers. Short expiry and bounded cleanup limit retained state. The request path and existing worker can reclaim a bounded batch after the stored expiry and rate window have elapsed. The worker reports only aggregate expired counts. Its cleanup can run while the API is idle. [Checkpoint139](../139-auth-rate-bucket-retention.md) Mutation budgets can use the same global keyed control mechanism. The defaults are 5 credential attempts, 30 peer attempts and 120 total attempts per minute; two concurrent expensive password operations per API process. These are prototype limits, not production capacity claims.

The API trusts its configured origin/hosts and direct ASGI peer, not arbitrary forwarded headers. Local launcher disables proxy-header trust. Deployment needs an explicit TLS/proxy configuration before use; deployed HTTP credential requests fail closed. No networking or device capture scope is expanded.

API boundaries enforce byte/header limits, duplicate-sensitive-header/duplicate-JSON-key rejection, finite JSON numbers and generic typed errors with server request IDs. Validation, database and unexpected errors must not echo bodies, cookies, authorization headers, hashes or raw exception strings. Request metadata logging is minimized. All auth/user routes are bounded and audited where they change sensitive state.

## Required evidence and limitations

[Checkpoint62](../62-mutation-authorization-deadlines.md) adds bounded protected
write authorization before SQL locks and visible-session resumption. A cleared,
visible browser state schedules coalesced read-only verification so a missed
lifecycle resume event cannot leave it checking indefinitely. Visibility and
pending remote authentication transitions are checked again after an in-flight
operation settles. Hidden/unmounted views and remote transitions remain blocked;
failed verification is terminal until explicit recovery. Login, logout and
domain writes are never retried automatically. Client scheduling confers no
authority; fresh server session/role/tenant verification remains mandatory.

Real PostgreSQL/API tests cover login/logout/rotation, expiry/revocation/version changes, last-admin protection, each role, foreign user IDs, forged locators, body spoofing, cookie flags, missing/wrong Origin/CSRF, malformed/oversized input, duplicate keys/headers, throttling across app instances, concurrent updates and commit/audit rollback. Unit tests cover password/proof behavior and safe errors. Extend migration/traceability/risks/runbook together.

This implements local credential authentication, not SSO/MFA, account recovery or production identity operations. Those existing later commitments remain. Global throttling is an availability tradeoff; distributed abuse, proxy attribution and capacity require later deployment hardening. Shared head locks intentionally favor correctness at MVP load; benchmark before changing the locking model.

Primary references checked: [FastAPI function-scoped dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/#early-exit-and-scope), [OWASP sessions](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html), [OWASP CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html), [argon2-cffi API](https://argon2-cffi.readthedocs.io/en/stable/api.html).
