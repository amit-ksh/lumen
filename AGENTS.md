# Codex Instructions — MediGuard

## Operating rules

1. Before coding, inspect repository files, git status, package manifests, migrations, running services and tests. Do not assume a clean/empty repo.
2. Read this file, relevant docs and applicable ADRs before implementation.
3. Work in small, reviewable increments: plan, implement, test, report.
4. Do not overwrite/delete user work, secrets, migrations or existing architecture without explaining impact and obtaining approval when destructive.
5. Never fabricate test results, compliance status, QNX support or telemetry.
6. Update tests, contracts, ADRs, risk register, traceability and docs when affected.

## Non-negotiable product boundary

- MVP is **agentless network monitoring**. Do not add a QNX agent or require target image changes.
- Do not claim process names, PIDs, executable paths, filesystem, syscall or device-internal telemetry.
- Do not add remote control, enforcement, blocking, isolation, reboot or automated clinical workflow actions.
- Use synthetic lab data only. Do not ingest real patient traffic, PHI or customer production captures.
- Do not inspect/store/forward packet payloads. Network metadata can still be sensitive.
- Alerts are investigative signals, not confirmed compromise. Silence/missing visibility is a telemetry gap, not proof of compromise.
- No UI/AI content may advise disconnecting, disabling, replacing or removing a medical device from clinical service.

## Technical conventions

- Keep the API a modular monolith unless measurable evidence justifies extraction.
- Use typed contracts at boundaries; validate Zeek JSON and API requests; reject malformed/oversized inputs safely.
- Use migrations for schema changes.
- Enforce `tenant_id` scoping in every tenant-owned query and write, even in the single-tenant demo.
- Sensor identity and tenant come from authenticated credentials mapped server-side. Never trust event-body `sensor_id`/`tenant_id` as authoritative.
- Ingestion must be idempotent. Retries/replay must not create duplicate events or alerts.
- Preserve source event time and server receive time separately.
- Keep alert severity, evidence confidence and identity confidence as separate fields.
- Detection rules are deterministic, versioned, testable and explainable.
- LLM is not a detection engine. It cannot create facts, change severity, suppress/close alerts, resolve incidents or invoke control actions.
- External LLM requests are optional, minimized and disabled by default in test environments.

## Security and privacy

- Use an OpenAI API key only when the user explicitly supplies it for this repository. Do not read or reuse OpenAI credentials from the cable repository, other repositories, global environment, profiles or credential stores. Keep external AI disabled until its existing review/enablement gates are satisfied.
- Never commit `.env`, private keys, credentials, patient records, real captures or customer identifiers.
- Hash stored sensor tokens; display raw tokens only once on creation/rotation.
- Use secure, HTTP-only, SameSite cookies in deployed environments. Do not put long-lived credentials in local storage.
- Add object-level authorization and tenant isolation tests for every resource endpoint.
- Parameterize SQL, avoid shell interpolation, bound batches/exports/pages, rate-limit sensitive endpoints and redact logs.
- Encode/escape untrusted strings from Zeek, DNS, hostnames, service labels and AI output.
- Never log authorization headers, cookies, raw secrets or packet payloads.

## Engineering gates

As applicable, every change must pass formatting/lint, static/type checks, unit tests, API/DB integration tests, detection regression tests, tenant/auth tests, dependency and secret scans, accessibility checks and production build. Do not weaken tests merely to get a green build. Explain skipped checks and create follow-up issues.

## Codex completion report

## Project skills and continuation

Discoverable project skills are in `.agents/skills/`. Use `mediguard-audit`, `mediguard-implement`, `mediguard-feature-plan`, `mediguard-release-review` and `mediguard-scenario` for the converted prompt workflows. Domain skills: `mediguard-ingestion`, `mediguard-database-auth`, `mediguard-detection`, `mediguard-ui`, `mediguard-environment`, `mediguard-ai`; load the one relevant to the current increment. Original `prompts/` files remain entry points.

Read `docs/implementation-state.md` when continuing this goal; dependency and feature commitments live in `docs/28-implementation-roadmap.md`. The user requests autonomous routine decisions while unavailable and a commit after each completed checkpoint. Preserve user changes and record actual verification before committing. Existing boundary approval requirements still apply.

## Codex completion report (continued)

Report: scope and requirement/ADR links; files inspected; implementation plan; files changed; commands/tests actually run and results; remaining risks/limitations; docs/traceability updates; next issue IDs.

Any request that conflicts with product boundaries requires explicit user approval and a new ADR before implementation. Do not silently reinterpret scope.
