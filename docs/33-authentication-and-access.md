# Authentication and access checkpoint

Verified 5 November 2026. This is the MG-020 server authentication increment and current MG-021/094 user-resource authorization evidence within CP5. It does not complete CP5 or the full application. All features and gates in the [roadmap](28-implementation-roadmap.md) remain retained.

## Scope and decisions

Requirements: FR-018/019 and NFR-002/004/005/006/012 in [acceptance](02-requirements-and-acceptance.md) and [traceability](traceability-matrix.md). Architecture: [ADR-0007](adr/ADR-0007-tenant-scope-from-day-one.md), [ADR-0011](adr/ADR-0011-development-and-session-topology.md) and [ADR-0012](adr/ADR-0012-browser-authentication-and-session-lifecycle.md). Threats: TH-005/006/008/014/015. No monitored data source, device action or external egress was added.

Before coding, inspected AGENTS.md, Git status, package manifests/locks, current migrations/models/repositories/audit, settings/health/API launcher, running services, tests, backlog, contracts, threats and risks. The prior committed baseline was clean; all 57 existing Python/PostgreSQL tests and all 13 service-doctor checks passed. Used the project implementation/database-auth skills. Implementation order was contract/ADR, additive schema, proof/password/session services, routes/HTTP boundary, real database/failure tests, live migration verification and this evidence update.

Implemented files are under `apps/api/src/mediguard_api/auth/`, `http_boundary.py`, `errors.py`, `main.py`, `settings.py` and Alembic `0003_browser_auth.py`. The first two applied migrations are unchanged. Updated the safe local launcher, bootstrap defaults, example configuration and health tests. New tests are in `apps/api/tests/test_auth_settings.py`, `test_session_proofs_passwords.py`, `tests/integration/test_auth_api.py` and `test_auth_boundaries.py`, with shared synthetic fixtures. Extended migration/history tests. A source inventory is maintained in `CONTENTS.txt`.

## Implemented behavior

- Argon2id password hashing, bounded expensive work, dummy verification for invalid identity, parameter caps and accepted-legacy-profile rehash with atomic audit.
- Opaque server-created session proof in an HttpOnly host-only cookie; only its domain-separated HMAC is stored. Verify proof before tenant-scoped lookup, then current user/version/active/expiry/revocation. Cookie credential is absent from JSON and logs.
- Login/logout/me/explicit rotation; 30-minute default absolute expiry; rotation retains expiry and invalidates old session/CSRF proofs. At most five active sessions per user, including concurrent logins; same-browser re-login replaces its previous session.
- Exact configured Origin for login and mutations, plus session-bound CSRF header for authenticated mutations. Secure/SameSite=Lax/Path=/ cookies; deployed Secure cookies use the `__Host-` prefix. Authenticated API responses and errors are no-store.
- Admin-only tenant-scoped user list/detail/create/access-change/revoke-sessions. User views omit credential hashes. UUID keyset pages cap at 100. Optimistic access changes return 409 on a stale version, revoke sessions atomically and preserve at least one active administrator. Analyst/viewer cannot use admin resources.
- Shared PostgreSQL login budgets: five per submitted credential routing pair, 30 per direct peer and 120 total per minute. Keys are HMAC-only global infrastructure state, not tenant data. Failed requests retain budget consumption. Admin mutation budget is 30 per minute. Two concurrent password operations per application instance bound expensive work.
- Sensitive state changes and audit share one transaction. Function-scoped authorization commits before HTTP success or a new cookie is sent. Shared/exclusive tenant-head locks serialize authorization against revocation and audit mutations.
- 4 KiB auth/user bodies, 16 KiB headers, 8 KiB URI, 10-second body receive limit, duplicate-sensitive-header/cookie/JSON-key rejection, finite JSON validation, explicit hosts, safe typed errors and server-generated request IDs. Current other API body ceiling is 1 MiB; ingestion batch/line limits still need its own implementation. Launcher disables untrusted proxy headers and raw access logging.

## API and local operation

See [endpoint surface](19-api-surface.md). `/openapi.json` includes typed user/session/error schemas. Login accepts `tenant_slug`, `username`, `password`; me and login return `user`, `csrf_token`, `expires_at`. The browser sends `X-CSRF-Token` on mutations. No query/body tenant, user ID, bearer token or role label grants authority. Foreign user IDs return the same 404 as missing resources; unknown/incorrect credentials receive a generic 401.

The local browser origin is `http://127.0.0.1:3000`, not an interchangeable localhost spelling. Defaults are `WEB_ORIGIN=http://127.0.0.1:3000`, `API_ALLOWED_HOSTS=["127.0.0.1","localhost"]` and `SESSION_TTL_SECONDS=1800`. Existing `.env` files remain preserved. Demo/production configuration requires HTTPS and Secure cookies. The frontend already forwards `/api/v1` to the loopback API; full browser login is not implemented yet. No seeded/shared/default account is claimed.

Run `python scripts/mg.py db-migrate` explicitly, then start `api` and `web` in separate terminals. `seed-demo` still returns `not_implemented` until MG-014. Test credentials are generated in fixture memory against private disposable test schemas, never the dev DB. Use `infra-test-up` then `test-db`; no dev volume is reset.

## Commands and observed evidence

| Command/check | Observed result |
|---|---|
| `python scripts/mg.py test-db` | **117 passed in 53.52 seconds**, including 58 real PostgreSQL tests; none skipped |
| `uv run --locked ruff check apps/api packages/contracts tests scripts` | Passed |
| `uv run --locked ruff format --check apps/api packages/contracts tests scripts` | 47 files already formatted |
| `uv run --locked mypy apps/api/src packages/contracts/src scripts` | Passed, 29 source files |
| `uv build --package mediguard-api --out-dir artifacts/build` | API sdist and wheel built |
| Locked `uv export --all-packages --no-emit-workspace`, then `pip-audit --disable-pip --require-hashes` | No known vulnerabilities found; pinned workspace source is covered by local checks |
| `python scripts/mg.py db-migrate` | Applied additive dev upgrade to `0003_browser_auth`; prior storage preserved |
| `python scripts/doctor.py --services` after restart | All 13 checks passed |
| Direct HTTP live/ready | Both 200, `stage: schema`, current migration head |
| Direct HTTP protected me/users without credentials | Both 401 |
| Direct HTTP login without Origin / unknown synthetic identity with configured Origin | 403 / 401; no-store; no success cookie; valid generated request ID |
| Direct HTTP extreme JSON exponent after boundary fix | 400 `invalid_json`, no-store, no success cookie; live/ready remain 200 |

The database suite covers empty/prior upgrades, no model drift, preservation of an existing audit digest across the new migration, subsequent chain append, tenant/user session FK enforcement, all current roles, foreign IDs/spoofing/cursors, forged proof rejected before any DB query, expiry/revocation/active/version invalidation, cookie flags, CSRF/Origin negatives, bad/oversized/chunked bodies, headers/cookies, no input/secret leakage, session limits, atomic login budgets across two app instances, concurrent request budgets, concurrent version conflicts and injected commit failures. Commit-failure tests verify no success cookie/response and no partial domain/audit state. HTTPS cookie behavior uses a synthetic HTTPS ASGI client, not a deployed proxy.

Initial table-set regression failed because the expected schema inventory predated the new tables; updated the inventory and reran the full suite. Fixture discovery failed during test organization after unused-import cleanup; replaced implicit imports with explicit fixture exports and reran. The secret scanner flagged literal invalid credentials in negative fixtures; only those exact lines carry explanatory allowlist annotations. No entire file or detector was excluded. Final source scan, link check and diff check are recorded in the [state ledger](implementation-state.md) after execution.

Final numeric-boundary review reproduced an unhandled `decimal.InvalidOperation` for an extreme JSON exponent. Added the failing API case, caught decimal parsing exceptions as a safe 400, reran all 117 tests and static/build gates, restarted the owned API and verified the same case over live HTTP. No test was weakened to pass.

Unchanged frontend build/browser/accessibility checks were not repeated in this backend increment; earlier prototype evidence remains in the [UI review](30-ui-reference-review.md). CI requires the PostgreSQL suite but has not run remotely. No push or deployment occurred.

## Remaining risks and next work

This is synthetic local integration evidence, not zero-defect, clinical, compliance, production TLS/proxy, penetration-test or capacity assurance. The local API process was restarted as process 9372 after migration; unrelated services were preserved. The old Windows API process had previously logged a connection-reset callback; this is not a successful deployment or resilience test.

Login UI, deterministic seed, password change/recovery, SSO/MFA, sensor credentials, inventory/detection routes and their role/tenant tests remain pending. Session history purge is part of retained MG-066; expiry/revocation already deny authentication. Shared budgets intentionally trade availability for bounded work; deployment still needs reviewed proxy attribution, request/DB timeouts, clock synchronization and abuse/load testing. Tenant-head serialization needs measurement before changing the concurrency design. Restricted DB privileges, independent audit anchoring and release gates remain open.

Next ready issues are MG-014 and MG-022–026: deterministic synthetic seed, tenant-scoped segments/devices/effective-dated identity mappings and sensor registry/credentials/heartbeat. Extend migrations and tenant/role/CSRF/concurrency evidence before wiring the production UI. Preserve all CP6–11 features and external boundary gates.

## Addendum: local MFA and OIDC lab (F6)

Added 24 November 2026 under [ADR-0052](adr/ADR-0052-local-mfa-and-oidc-lab.md) and [checkpoint c017](c017-local-mfa-oidc-lab.md): TOTP factors with recovery codes, a sign-in challenge that issues no session until the second step, an optional per-tenant MFA requirement, and an OIDC lab with PKCE, state, nonce and tenant-scoped (issuer, subject) mapping. The password path for users without MFA is unchanged. Customer IdP federation and SAML stay gated.
