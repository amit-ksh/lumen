# Developer environment and verification

Current developer schema is **0018_workspace_settings**, from
[checkpoint60](60-workspace-settings-contract.md). Its additive owned upgrade
retains all 50 prior tables and preserves 509 non-revision rows by counts,
45 non-secret fact-table digests, the private bundle and audit validity. Native
OpenAPI reports 70 total/61 browser operations; all three real roles and
inherited no-op/denials pass. New API12244/worker27900 launchers retain web24700;
all 13 doctor/service checks pass. Sensor administration is under
[checkpoint56](56-sensor-administration-workspace.md). The 9 November continuation
started the two existing MediGuard DB containers and restored owned hidden API/
worker/web processes without resetting, reseeding or changing normal credentials.
All 13 doctor/service checks pass. Consult state and actual process liveness
before acting on recorded IDs. Earlier schema and service paragraphs below are
historical evidence, not instructions to downgrade or run an obsolete migration.

Checkpoint51 head was `0016_investigation_workflow`, with human/manual APIs under
[checkpoint 51](51-human-investigation-workflow.md). Stop the old API and
continuous worker before explicit `db-migrate`; restart both after upgrade,
since workers now register typed workflow handles transactionally. No automatic
startup migration or reset occurs. Native 0015→0016 preserves all 438 original
rows/43 tables and the private bundle, adds eight labelled registrations and
leaves five human-data tables empty. Subsequent real-role HTTP verification
intentionally creates one synthetic manual case with eight human actions;
original domain facts remain unchanged and audit verifies. All 13 service
checks pass after restoring API/worker/web. Full gate/commit evidence is in the
state ledger; older paragraphs below are historical checkpoint records.

The [Zeek header checkpoint](41-zeek-header-verification.md) adds `python scripts/mg.py zeek-verify` / `zeek-replay`. First pull the exact reference from `infra/zeek/runtime.json`; normal verification uses `--pull never`. It runs only fixed generated headers in non-root, networkless, capability-free, read-only/bounded containers and retains metadata proof. It has no host capture/input-path CLI. Payload-sentinel authorization and the failed image security scan (MG-107) remain gates; the runtime is not accepted for release or live capture. The scanner ran separately against a public image without application credentials/data or a Docker socket.

Current additive migration is `0008_source_sessions`: [reviewed fixture source evidence](40-reviewed-source-sessions.md). It preserves the existing seed/credentials and adds no dependency. Exact reviewed catalog resources ship in the contracts wheel, rather than depending on a developer checkout path. After verified upgrade the normal loopback API was restarted as launcher 22520; readiness, live schema parity and authenticated catalog/register/retry/detail passed with the existing private synthetic sensor credential. Registration does not ingest events or update contact. Older checkpoint paragraphs below retain their historical evidence.

The [live workspace checkpoint](39-live-inventory-workspace.md) adds `pnpm test:app` / `python scripts/mg.py test-app`: a coordinator-owned random schema in the separate loopback test DB, current migrations/fictional seed, private ephemeral account delivery, loopback API and Next port 3100/separate build directory. Run `python scripts/mg.py infra-test-up` first. Production rejects the test proxy setting. Test services stop before only owned schema/files are removed; no developer data is reset. Traces/video and automatic failure screenshots are disabled for this credentialed suite. CI configures the same gate, but remote/Linux execution remains unverified. Normal local API/web ports remain 8000/3000 and use the existing private lab seed.

Initial supported route: native Windows/PowerShell at this repository, Docker Desktop Linux engine, Node 24.22.2, pnpm 10.33.4, Python 3.13.18 and uv 0.13.7. WSL2 Ubuntu 26.04.1 is available for later sensor work. Existing global defaults are preserved; project Volta pins select Node locally. Dependencies resolve into committed `pnpm-lock.yaml` and `uv.lock`. Source evidence and actual checks are in [state](implementation-state.md).

PostgreSQL image: `postgres:18.6@sha256:3a4264520e121176619f54ff867d12774bc81e95e7b84db58d63bccdb6144b81`. Docker readiness and both API health endpoints were exercised successfully. `.env` is ignored and contains generated local-only secrets. Use `pnpm exec node --version` to confirm the script runtime: pnpm's launcher may report the user's global Node 22, while `useNodeVersion` selects 24.22.2 for project scripts.

ESLint 9.39.5 is temporarily retained because the current Next React/accessibility/import plugins do not declare ESLint 10 compatibility. This deprecated development-tool constraint is tracked as MG-105; it must be revisited before release. A moderate minimatch advisory found during setup was fixed with a narrow `@typescript-eslint/typescript-estree>minimatch` override to 11.0.1. Lint/types and the dependency scan were rerun; no known JavaScript vulnerabilities remained. Python locked dependencies also passed pip-audit. No scanner proves absence of vulnerabilities.

Secret scanning uses detect-secrets 1.5.0 on Git-tracked and nonignored source. It skips binary media/font/icon assets and narrowly filters pnpm's exact parsed SHA-512 integrity field plus four named SHA-256 field types in the exact reviewed `data/fixtures/zeek-9.0.1/manifest.json`. Negative tests reject unrelated paths, token keys, malformed digests and additional same-line content. Nonfunctional documentation placeholders and intentionally invalid test literals carry local comments. No entire source/lockfile or detector is disabled.

## First run

Install the exact toolchain using official distributions. This workstation uses project-local uv at `.tools/uv/bin/uv.exe`, installed with `python -m pip install --target .tools/uv uv==0.13.7`; other systems may put the same uv version on PATH. Volta users can `volta fetch node@24.22.2` without changing their global default.

```powershell
pnpm install --frozen-lockfile
.tools/uv/bin/uv.exe sync --locked --all-packages
python scripts/bootstrap_env.py
python scripts/mg.py doctor
python scripts/mg.py infra-up
```

The bootstrap creates local random secrets without printing them; an existing `.env` is preserved. Do not paste generated values into issues or commits. Start API and web in separate terminals:

```powershell
python scripts/mg.py api
python scripts/mg.py web
```

API listens on loopback port 8000, web on loopback 3000, local PostgreSQL on loopback 5432. `python scripts/doctor.py --services` checks running services. `/health/ready` requires migration `0014_event_browse` and responds with `stage: schema`; missing/wrong schema returns 503. Run `python scripts/mg.py db-migrate` explicitly before starting a new checkout. Current authentication/inventory/sensor/baseline APIs, seed, login/inventory UI, reviewed source/ingestion/completion, fixture forwarder and NET-001/002/003 worker are implemented. SYS-001 durable gap/recovery and continuous worker are implemented under [checkpoint 47](47-durable-sensor-visibility.md); full workflows remain pending. Same-origin `/api/v1` forwarding is configured. See [state](implementation-state.md), [live workspace](39-live-inventory-workspace.md) and [NET-003 windows](46-net003-event-time-windows.md).

## Commands and pending capabilities

`python scripts/mg.py --help` and `make help` list local tasks. `infra-down` stops services and preserves the named database volume. `test`, `lint`, `build`, and `test-e2e` run installed checks. `db-migrate` applies additive Alembic revisions. `seed-demo` explicitly provisions only the named loopback developer lab under local-demo gates; random credentials are delivered privately to ignored `data/generated/local-demo/credentials.json`, never stdout. Repeats preserve operator changes. There is no reset/drop-volume/force command. `zeek-replay` runs the gated header-only exercise; `forwarder` replays the fixed reviewed metadata fixture; `worker` drains supported versioned tasks and reports unsupported/outstanding/failed work. It is finite. `python scripts/mg.py worker-follow` explicitly processes bounded tenant pages continuously, fairly rotates queues, reports scheduled future timers separately and backs off on unavailable infrastructure. Stop with Ctrl+C; no queue history is deleted. Full scenario/capacity/production operational acceptance remains pending. Make `dev` explains the two-terminal workflow.

Run `python scripts/mg.py infra-test-up` to generate separate ignored `.env.test` credentials and start the disposable PostgreSQL test DB on loopback 55432. Run `python scripts/mg.py test-db` for the mandatory real-DB gate, then `infra-test-down` to stop it. Test schemas are owned random names and cleaned after each test; tests reject the dev DB/user. A missing test DB fails `--require-postgres`; ordinary `test` can run units without it and reports skipped PostgreSQL tests explicitly. Neither command resets development storage.

Existing [setup document](05-environment-setup.md) remains the broader target. This record takes precedence for the currently verified host route and executable command interface. No Zeek/live-capture compatibility, QNX support, auth/tenant guarantee or production readiness is established by successful boot. Exact PostgreSQL digest is recorded after the pull and verified by Compose readiness.

## Testing and release limits

Current browser contract tooling: `pnpm api:generate`, read-only `pnpm api:check` and `pnpm test:client` are implemented under [ADR-0017](adr/ADR-0017-generated-browser-contract-and-transport.md), with [evidence](38-browser-contract-and-client.md). Production web prebuild checks contract drift; it does not silently generate changes. Current locked generator/test pins are openapi-typescript 7.13.0, Ajv 8.20.0, ajv-formats 3.0.1 and esbuild 0.28.2. esbuild's install script remains disabled; the optional local platform binary passed browser bundling. The host pnpm CLI shim may emit a system-Node engine notice while `pnpm exec node` and project scripts use 24.22.2; no global host runtime was changed. Remote/Linux CI remains unverified.

An isolated clean Git checkout of `f7f5627` installed both frozen lockfiles, passed the nine Python tests and built the production web app without the main workspace's `.env`. The same machine/cache was used; this is clean-checkout evidence, not a new-machine or complete demo acceptance. The nested-checkout Next warning only concerned ignoring the outer repository's workspace configuration.

Unit/contract tests cover configuration, safe health errors, reviewed fixture catalogs and bounded metadata normalization. PostgreSQL migration/tenant/auth/audit tests cover current resource modules; real application browser tests supplement the prototype and transport checks. Complete future-resource authorization, detection regression, container release/SBOM and restore remain CP6–9 work. CI configures these current checks, but remote execution remains unverified. Do not replace blocked checks with passing placeholders.


[Event metadata checkpoint](48-normalized-event-read-api.md) adds analyst/admin
list/detail, 44 total/35 browser operations and index-only migration 0014.
Use explicit `db-migrate` before restarting API/worker at the new head; startup
never changes the schema. Native upgrade preservation and real-role reads are
recorded in that checkpoint. Full event/alert/incident workflow UI remains open.

[Typed investigation checkpoint](50-typed-investigation-read-api.md) adds
51 total/42 browser operations and index-only migration 0015. Native upgrade
preserves 426 rows/43 tables and the private bundle; all three real synthetic
roles read eight alerts/eight incidents while viewer raw-event access is denied.
Owned API/web are restored after upgrade/build. Existing stopped MediGuard DB
containers were restarted without volume reset. Final service/browser/regression
results, including an incomplete interrupted run, are in the state ledger.
