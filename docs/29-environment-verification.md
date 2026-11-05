# Developer environment and verification

The [live workspace checkpoint](39-live-inventory-workspace.md) adds `pnpm test:app` / `python scripts/mg.py test-app`: a coordinator-owned random schema in the separate loopback test DB, current migrations/fictional seed, private ephemeral account delivery, loopback API and Next port 3100/separate build directory. Run `python scripts/mg.py infra-test-up` first. Production rejects the test proxy setting. Test services stop before only owned schema/files are removed; no developer data is reset. Traces/video and automatic failure screenshots are disabled for this credentialed suite. CI configures the same gate, but remote/Linux execution remains unverified. Normal local API/web ports remain 8000/3000 and use the existing private lab seed.

Initial supported route: native Windows/PowerShell at this repository, Docker Desktop Linux engine, Node 24.22.2, pnpm 10.33.4, Python 3.13.18 and uv 0.13.7. WSL2 Ubuntu 26.04.1 is available for later sensor work. Existing global defaults are preserved; project Volta pins select Node locally. Dependencies resolve into committed `pnpm-lock.yaml` and `uv.lock`. Source evidence and actual checks are in [state](implementation-state.md).

PostgreSQL image: `postgres:18.6@sha256:3a4264520e121176619f54ff867d12774bc81e95e7b84db58d63bccdb6144b81`. Docker readiness and both API health endpoints were exercised successfully. `.env` is ignored and contains generated local-only secrets. Use `pnpm exec node --version` to confirm the script runtime: pnpm's launcher may report the user's global Node 22, while `useNodeVersion` selects 24.22.2 for project scripts.

ESLint 9.39.5 is temporarily retained because the current Next React/accessibility/import plugins do not declare ESLint 10 compatibility. This deprecated development-tool constraint is tracked as MG-105; it must be revisited before release. A moderate minimatch advisory found during setup was fixed with a narrow `@typescript-eslint/typescript-estree>minimatch` override to 11.0.1. Lint/types and the dependency scan were rerun; no known JavaScript vulnerabilities remained. Python locked dependencies also passed pip-audit. No scanner proves absence of vulnerabilities.

Secret scanning uses detect-secrets 1.5.0 on Git-tracked and nonignored source. It skips binary media/font/icon assets and only filters pnpm's exact parsed SHA-512 integrity field in `pnpm-lock.yaml`; a test proves unrelated filenames, token keys and additional content are not excluded. Nonfunctional documentation placeholders and an intentionally invalid short-secret test input carry local comments. No entire source/lockfile or secret detector is disabled.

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

API listens on loopback port 8000, web on loopback 3000, local PostgreSQL on loopback 5432. `python scripts/doctor.py --services` checks running services. `/health/ready` requires migration `0007_baselines` and responds with `stage: schema`; missing/wrong schema returns 503. Run `python scripts/mg.py db-migrate` explicitly before starting a new checkout. Authentication/users, inventory/mappings, sensor credential/heartbeat, baseline approval/history APIs and initial synthetic inventory/policy seed are implemented; ingestion/detection and real login/resource UI remain pending. Same-origin `/api/v1` forwarding is configured. See [authentication](33-authentication-and-access.md), [inventory](34-inventory-and-static-identity.md), [sensors](35-sensor-credentials-and-heartbeat.md), [seed](36-demo-seed.md) and [baseline evidence](37-baseline-publication.md).

## Commands and pending capabilities

`python scripts/mg.py --help` and `make help` list local tasks. `infra-down` stops services and preserves the named database volume. `test`, `lint`, `build`, and `test-e2e` run installed checks. `db-migrate` applies additive Alembic revisions. `seed-demo` explicitly provisions only the named loopback developer lab under local-demo gates; random credentials are delivered privately to ignored `data/generated/local-demo/credentials.json`, never stdout. Repeats preserve operator changes. There is no reset/drop-volume/force command. `zeek-replay` and `forwarder` still fail with `not_implemented`. Make `dev` explains the two-terminal workflow.

Run `python scripts/mg.py infra-test-up` to generate separate ignored `.env.test` credentials and start the disposable PostgreSQL test DB on loopback 55432. Run `python scripts/mg.py test-db` for the mandatory real-DB gate, then `infra-test-down` to stop it. Test schemas are owned random names and cleaned after each test; tests reject the dev DB/user. A missing test DB fails `--require-postgres`; ordinary `test` can run units without it and reports skipped PostgreSQL tests explicitly. Neither command resets development storage.

Existing [setup document](05-environment-setup.md) remains the broader target. This record takes precedence for the currently verified host route and executable command interface. No Zeek/live-capture compatibility, QNX support, auth/tenant guarantee or production readiness is established by successful boot. Exact PostgreSQL digest is recorded after the pull and verified by Compose readiness.

## Testing and release limits

Current browser contract tooling: `pnpm api:generate`, read-only `pnpm api:check` and `pnpm test:client` are implemented under [ADR-0017](adr/ADR-0017-generated-browser-contract-and-transport.md), with [evidence](38-browser-contract-and-client.md). Production web prebuild checks contract drift; it does not silently generate changes. Current locked generator/test pins are openapi-typescript 7.13.0, Ajv 8.20.0, ajv-formats 3.0.1 and esbuild 0.28.2. esbuild's install script remains disabled; the optional local platform binary passed browser bundling. The host pnpm CLI shim may emit a system-Node engine notice while `pnpm exec node` and project scripts use 24.22.2; no global host runtime was changed. Remote/Linux CI remains unverified.

An isolated clean Git checkout of `f7f5627` installed both frozen lockfiles, passed the nine Python tests and built the production web app without the main workspace's `.env`. The same machine/cache was used; this is clean-checkout evidence, not a new-machine or complete demo acceptance. The nested-checkout Next warning only concerned ignoring the outer repository's workspace configuration.

Unit/contract tests cover configuration, safe health errors and bounded metadata normalization. Foundation migration/tenant/audit tests now run on real PostgreSQL; [foundation evidence](32-contracts-and-database-foundation.md) defines their scope. Full auth/tenant resource coverage, detection regression, container release/SBOM and restore evidence remain CP5–9 work. Browser checks still cover the mockup/scaffold. CI now requires the foundation PostgreSQL gate alongside existing checks, but remote CI execution is unverified. Do not replace blocked checks with passing placeholders.
