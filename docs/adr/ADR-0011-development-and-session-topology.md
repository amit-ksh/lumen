# ADR-0011: Local development and same-origin session topology

- Status: Accepted for implementation
- Date: 2026-11-05
- Extends: ADR-0003, ADR-0007, ADR-0008

## Decision

Keep the user's repository at `D:\personal\apps\mediguard`. Support and test native Windows for web/API development and Docker Desktop Linux containers for PostgreSQL. Existing Ubuntu WSL2 is available for sensor validation. Linux-home clones remain recommended for Linux-heavy work; moving or duplicating the active repository is not a setup requirement. Do not install another Docker daemon or modify network capture settings automatically.

Pin Node 24 LTS to a verified patch, pnpm 10.33.4, Python 3.13 to a verified supported patch and uv 0.13.7. Lock Python dependencies in one uv workspace, TypeScript dependencies in one pnpm workspace. Next.js/React versions must match current verified registry compatibility. Hugeicons supplies outline UI icons. Avoid adding a message broker: durable work uses PostgreSQL in the modular monolith.

Browser requests use the web origin and `/api/v1` reverse proxy to FastAPI. Server routes do not access the DB directly. Production proxy and trusted-host configuration are explicit; no permissive CORS. Opaque random session tokens are stored only as hashes server-side, with expiry, rotation and revocation. Deployed cookies are Secure/HttpOnly/SameSite=Lax; local HTTP exceptions are allowed only for loopback development. Mutations with cookie auth require a session-bound CSRF token and allowed Origin. Sensor bearer endpoints do not accept browser session authority. Test viewer, analyst and admin permissions independently of UI visibility.

Audit append and domain mutations share a transaction. Serialize the tenant chain head with a lock and monotonic sequence. Canonical JSON uses UTF-8, sorted keys, UTC microseconds, no nonfinite values and a versioned encoding. Verification detects changed/missing internal entries against known head/count; privileged full rewrites or deletion of the last entries cannot be ruled out without an independent anchor. Preserve this limitation in UI and release docs.

## Consequences

Local web startup uses the existing WEB_ORIGIN as its port authority and passes
that port explicitly to Next. Local tasks require HTTP loopback on a nonprivileged
port; deployed HTTPS validation is unchanged. Conflicts fail rather than silently
changing the browser origin. Doctor queries the same configured origin and checks
bounded MediGuard HTML/schema-health identity, not HTTP200 alone. Proxy bypass is
limited to these local service probes. [Checkpoint78](../78-configured-local-startup.md)
records the reproduced false-ready failure and actual browser/origin acceptance.

Development exceptions cannot accidentally become deployed defaults: runtime settings reject demo seed, insecure cookies and external AI in test/deployed configurations as appropriate. Separate local/test DB credentials and names; no implicit reset. Expose DB only to loopback in local Compose; production does not publish it. No feature is marked complete on the strength of configuration alone.
