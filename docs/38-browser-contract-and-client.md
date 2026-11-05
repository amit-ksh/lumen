# Generated browser contract and client checkpoint

Date: 5 November 2026. Scope: MG-106 OpenAPI snapshot/generated client, extending current MG-020/021/061/094 boundary evidence. Requirements: FR-018/019 and NFR-001/002/004/005/006; [ADR-0017](adr/ADR-0017-generated-browser-contract-and-transport.md), ADR-0011/0012. This is the browser transport foundation; Sprint 1/2 and the real application remain incomplete.

## Inspection and implementation

Initial HEAD `c3ff5fb`, clean worktree. Read AGENTS, implementation state, audit/roadmap/backlog, API/data/auth/topology/UI contracts, PRODUCT/DESIGN and implement/UI skills. Inspected Python/Node manifests and locks, migrations, factory/auth/request boundary, existing PostgreSQL/unit/browser fixtures, web config/AGENTS and the installed Next fetch/rewrite guides. Doctor/service inspection passed all 13 checks before changes. Previous goal turn was concrete progress (baseline commit), not a status-only wait.

Plan: freeze the authoritative offline schema → generate static/runtime browser contracts → implement fixed-origin session transport → test adversarial data, races and actual browser behavior → add drift/CI/build gates → verify and commit. No migration or dependency service was added.

Moved app construction into `factory.py`, retaining `main.create_app` and `main:app` compatibility. Added authorization-derived OpenAPI metadata and isolated export script. Added checked `packages/contracts/openapi.json`, generated types/operation map/standalone validators, browser transport, Node/runtime/type-negative tests and Chromium transport tests. Tightened CSRF/status output schemas to actual existing wire behavior. Added local generation/check tasks, CI/prebuild drift gates, explicit ESM web package type and locked generator/test dependencies. Updated docs, sprint/backlog/traceability/threat/risk/state and source inventory. Existing feature commitments, migrations, secrets and prototype assets were preserved.

## Commands and use

```powershell
pnpm api:generate
pnpm api:check
pnpm test:client
pnpm test:ui
pnpm build
```

Generation uses the locked Python environment plus pinned Node tooling. `api:check` is read-only and runs in CI/prebuild; ordinary builds do not silently regenerate an incompatible contract. Generated files must change with reviewed API schema changes. The standalone CJS file is exempt from handwritten-style ESLint checks only; generation drift, formatting, static interfaces and runtime/browser tests still gate it. The rest of the application remains linted. Ajv runtime helpers are bundled; no unsafe-eval is needed by the generated validators.

Create a `BrowserApi` inside the eventual browser session provider, then call `request(operationId, typedArguments, {signal})`. Login/me/rotation establish in-memory CSRF; logout or current 401 clears it. State-changing calls require that proof. Read calls still require a real server cookie; knowing an operation ID confers no authority. Inspect `ApiFailure.code`, `outcome`, optional status/request ID/retry hint; use safe messages and reconcile unknown mutations before another attempt. Clear dependent query/resource state when client generation/identity changes. No real screen is wired to this client in this checkpoint.

## Evidence and corrections

Final `python scripts/mg.py test-db`: **363 passed in 298.83s**, including **192 real PostgreSQL tests**; none skipped. Four new schema tests verify current snapshot/classification, hostile inherited configuration without DB/dotenv reads, read-only missing/stale drift behavior and fail-closed future anonymous eligibility. Subsequent targeted schema recheck passed all four after refining leak assertions.

`pnpm test:client`: **41 passed**, plus compiled negative type cases for machine calls, missing bodies/IDs, authority fields, role/version mismatch and absent credential fields. Tests cover CSRF lifecycle, fixed fetch policy, pages/paths, safe HTTP/error hints, malformed/unknown fields, non-JSON/UTF-8, bounds/stream cancellation, unsafe integers, invalid session output, deadline/network/abort outcomes, stale results/late 401, serialized auth changes and isolated instances. No test used a real user credential.

Added cross-runtime PostgreSQL test: every one of the 33 browser operations executes against the real migrated database/API, then all **66 request/response samples** pass the generated JavaScript validators. This covers real IP/timestamp/enum/null serialization, pagination, approvals/history, one-time issuance, role/version changes, rotation/revoke/archive and login/me/rotation/logout. Samples stay in process memory/stdin between owned test processes; raw credentials/tokens are never emitted or written to artifacts. It uses fixture-owned synthetic tenants and an enforced pinned Node runtime. The targeted case passed in 4.76s; the expanded full regression is recorded in the state ledger.

`pnpm test:ui`: **8 passed in 7.9s**, including four new desktop/mobile transport cases and four existing prototype interaction/accessibility cases. A worker-owned ephemeral loopback HTTP server verifies real gzip decoding, browser-supplied Origin, cookie/CSRF behavior, HttpOnly cookies, empty browser storage, logout and standalone validation under a strict CSP. Its synthetic cookie cannot authenticate to MediGuard. This is transport evidence, not real login/inventory UI acceptance. Every owned test server closes after its test.

Ruff check/format (96 Python files), strict mypy (56 sources), web ESLint, web/client-test TypeScript, Prettier check, API sdist/wheel and Next production build passed. Frozen pnpm install passed; JavaScript moderate-level and locked Python dependency audits reported no known vulnerabilities. Production prebuild checks both frozen schema and generated files. A negative control appended a newline to an owned generated file: `api:check` rejected the drift without rewriting it; exact original bytes were restored and the normal check passed. No generated drift remains.

Owned API restarted as process 17748 on the unchanged `0007_baselines` schema. Live `/openapi.json` equals the frozen contract exactly (36 operations, 33 browser-eligible); readiness is 200/current schema and anonymous inventory is 401/no-store. All 13 doctor/service checks passed. Marked collection independently confirms 192 PostgreSQL cases. Final source scan: 247 text files, zero findings; source inventory: 253 entries; 49 distinct local Markdown targets exist; `git diff --check` passed. No push/deployment occurred.

Review corrected inherited settings parsing by using constructor-only schema settings and disabling dotenv sources. The pinned FastAPI's lazy inclusion required annotating concrete routers instead of assuming app.routes contains resolved API routes. CSRF format was checked against the actual versioned proof and added to the API schema. Node strip-only tests required erasable class fields; explicit ESM removed module reparsing warnings. The first compressed-response route mock did not model browser decoding; replaced it with an actual worker-owned HTTP/gzip server. Compiler-produced CommonJS style caused ESLint errors; narrowed its exemption to the single generated artifact and retained generation, formatting, static-interface and runtime gates. Secret scan initially flagged two deliberately invalid/rejected test literals; added inline fixture-only annotations, with no broad exclusions. No functional tests or security constraints were weakened.

Tooling notices remain: the host pnpm CLI shim can start under system Node 22 and print engine warnings while project `pnpm exec node`/scripts use verified Node 24.22.2; no global runtime was changed. esbuild's install script remains disabled and its optional platform binary passed browser bundling. The CLI may still print an ignored-script notice. ESLint peer compatibility remains MG-105. Remote/Linux CI and fresh-machine setup are unverified.

## Remaining work

Runtime schema checks do not prove business-rule correctness or replace server auth/tenant authorization. No client can guarantee rollback after cancellation or prevent a caller retaining already-returned data. The eventual session/query provider must invalidate old resource state; deployed proxy/TLS/CSP/abuse/clock/retention/recovery and independent release review remain open. No production deployment, push, external AI or live capture occurred.

Next ready UI foundation: MG-020/022/051 real browser login/session and approved inventory, using current backend/client contracts and the light Hugeicons reference. This is the existing Sprint 2 vertical slice, not early acceptance of the CP8 analyst workflow. MG-030 strict Zeek profile and MG-011/090 source sessions/events, followed by MG-033/035/091 ingestion/dedup/outbox, remain pipeline work. Event/alert/incident schemas, all four rules/scenarios, full analyst workflow, release and retained P1/P2 features are still required.
