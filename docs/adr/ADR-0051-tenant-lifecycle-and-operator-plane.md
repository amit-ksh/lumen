# ADR-0051 - Tenant lifecycle and the local operator plane (local lab only; commercial tenancy gated)

- Status - Accepted for F5 local implementation ([checkpoint c016](../c016-tenant-lifecycle.md)). Builds on [ADR-0007](ADR-0007-tenant-scope-from-day-one.md), [ADR-0012](ADR-0012-browser-authentication-and-session-lifecycle.md), [ADR-0015](ADR-0015-deterministic-local-demo-provisioning.md) and [ADR-0033](ADR-0033-user-administration-review-and-self-access.md). A commercial tenancy model, billing and any customer-facing onboarding stay gated.
- Date - 2026-11-24.
- Backlog - MG-089, MG-094; OD-010.

## Context

Tenant scoping exists everywhere (ADR-0007) but a tenant could only be created by the demo seed or by test helpers, and there was no way to stop a tenant. Adding a second tenant also needs proof that no existing endpoint leaks across the boundary. A cross-tenant browser role would be a large new authority (it can read every tenant), so it is not introduced.

## Decision

1. **Operator plane is a CLI only.** `scripts/mg.py tenant-onboard`, `tenant-suspend` and `tenant-resume` run `python -m mediguard_api.tenancy`. There is no HTTP surface and no cross-tenant browser role. Every command first checks the lab configuration and refuses otherwise (error `lab_configuration_required`, no database access, no file written): `app_env` must be `development`, external AI off, and the database a loopback PostgreSQL on the developer ports (5432 or 55440-55449) named `mediguard_dev` for user `mediguard` with no URL query. Output is value-free codes; no secret is printed.
2. **Onboarding** creates the tenant, its audit head, an `onboarded` lifecycle event, a `tenant.created` audit record and the first administrator. The administrator password is generated, hashed with the existing Argon2id parameters, and delivered once in an exclusive, ignored private file `data/generated/tenants/<slug>/credentials.json` through the ADR-0015 mechanism (written and fsynced before the domain commit, never overwritten, never printed). A retry with the same bundle is a no-op; an existing slug without a matching bundle is `slug_conflict`; a bundle for another slug or user is `bundle_conflict`. The slug is validated (`^[a-z][a-z0-9-]{1,62}$`) and is also unique in the database. A transaction advisory lock serializes concurrent onboarding.
3. **Lifecycle state.** `tenants.lifecycle_state` is `active` or `suspended` (check constraint). `tenant_lifecycle_events` is append-only (row triggers for update and delete, a statement trigger for truncate) with a transition check (`onboarded` has no prior state; `suspended` goes active to suspended; `resumed` the reverse). Suspend and resume are idempotent: repeating one records nothing. Each change also writes a system-actor audit record (`tenant.suspended`, `tenant.resumed`).
4. **Suspension enforcement.**
   - Suspending takes a full lock on the tenant audit head, which waits for in-flight authorization (those hold key-share locks) and blocks new ones until it commits, then revokes every browser session of the tenant.
   - Login: after the password check, a valid credential for a suspended tenant gets `403 tenant_suspended` (audited as a denied login with reason `tenant_suspended`); an invalid credential still gets the generic `401`, so suspension is revealed only to someone holding valid credentials.
   - Sessions: `resolve_session` also refuses a suspended tenant (defense in depth, for a race). Resuming does not revive old sessions.
   - Sensors: a valid bearer token for a suspended tenant gets `403 tenant_suspended` on heartbeat, ingest and the source endpoints; a wrong token still gets `401`. No event, heartbeat or batch is written for a refused call.
   - Suspension is an administrative state, not evidence about any device. It does not delete data, change retention, or run any control action.
5. **Tenant profile API.** `GET /api/v1/tenant` returns the caller's own tenant (`id`, `slug`, `display_name`, `lifecycle_state`, `created_at`) for every role; a query string is refused. `PATCH /api/v1/tenant` is administrator-only with CSRF and the admin mutation budget, accepts `display_name` only (the contract forbids every other field, 1-100 readable characters, trimmed) and audits `tenant.updated` only when the value changes. The tenant always comes from the session, never from the request.
6. **UI.** Settings shows a Tenant profile panel (administrator edit of the display name; the operator tasks are stated as CLI-only). A 403 on sign-in or on the session check shows a suspended-state screen with no workspace data and no device or clinical advice.
7. **Isolation evidence.** A sweep generated from the OpenAPI operation list (every session-authenticated operation) populates tenant A through the real pipeline, then calls each operation from a tenant B administrator session with A's real ids, signed cursors and filters. Path-identified operations must answer 404 or 403; no response may contain any A row id; request bodies carrying A's ids must be refused; and A's rows (count and content digest of every `tenant_id` table) must be unchanged. A path parameter that the sweep cannot map to A rows fails the test. The token-authenticated operations are an exact reviewed list.

## Boundaries kept

Agentless, passive, synthetic lab data only; no payload; no remote control, blocking or isolation. Suspension never changes alert severity, evidence confidence or identity confidence and is never presented as a finding. No copy advises changing a device's clinical service. No cross-tenant read exists in the browser or the API.

## Not decided here (gated)

Commercial tenancy, billing, self-service onboarding, tenant deletion or export, per-tenant encryption keys, and deployment-grade operator authentication. The CLI is a local-lab convenience under the operating-system account that already holds the database credentials.
