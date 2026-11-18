# Developer environment and verification

[Checkpoint125](125-source-retention-local-promotion.md) promotes the verified source-retention workflow
to the local developer app on schema0022. Its exact protected backup, historical
row and index preservation, disabled default, live authority and readiness
are verified. Later retention policies and full release gates remain open.

[Checkpoint124](124-source-retention-deployment-rehearsal.md) verifies the isolated source-retention schema
cutover and recovery of an approved partial purge. A post-approval backup
preserves the expiry fence, and the worker finishes the same run after
restore. Developer promotion, older-backup reconciliation and all later
retention classes remain open.

[Checkpoint117](117-source-expiry-machine-guards.md) verifies the restored
Docker/app environment and finishes the original main native gate:1946 pass,
4 capacity deselected. The isolated retention branch now fences all five
source-bound machine operations on persisted expiry; auth/tenant ordering,
Forwarder halt and exact pre-expiry receipts are preserved. No producer or
retention switch is enabled; all read/worker consumers, eligibility, cleanup,
admin API/UI and every later MG-066 entity remain required. Developer schema20
and data stay unchanged. Complete feature/image/egress/release gates remain open.

[Checkpoint112](112-local-siem-receiver.md) adds the approved loopback-only Elastic
fixture receiver and [Compose startup](../infra/siem/compose.yml). Actual TLS/key/
exact create/readback/replay/permission checks and data-preserving Compose
recreation pass. Credentials/CA stay outside Git; Linux0400 secret files avoid
Windows bind-mode777 rejection. Client key7-day and certificate30-day expiry
require deliberate private rotation. Actual image scan retains16 HIGH/12 MEDIUM findings;
MG-111/R-033 block image/full release. Existing API8000/web3001 and both PostgreSQL services
are preserved; no AI or general application-data forwarding is enabled.

[Checkpoint110](110-docker-reinstallation-recovery.md) recreates the pinned
developer/test PostgreSQL containers after the user's Docker reinstallation.
The encrypted point-in-time backup restores52 tables/520 rows exactly, with
schema0020, valid audit and no migration drift. API/worker/web3001 and all13
readiness checks pass; real three-role logins and viewer event denial pass.
Later unbacked changes are not claimed recovered. Native implementation work
has resumed; complete UI and existing image/release gates remain open.

[Checkpoint105](105-ocsf-ecs-integration.md) locally integrates the independent
MG-083 OCSF1.6.0/ECS9.2.0 adapter on top of checkpoint104. Primary853 functional
cases and114 installed-wheel/source-archive adapter cases pass, zero skips or
warnings. Whole Python static checks,151-source typing, unchanged77/68 contracts,
three package builds and79-package zero-advisory audit pass. All81 existing package
identities remain; five test packages are absent from production. Delivery and
external destination authorization remain MG-084. Final preservation,13 readiness
checks and23-file zero-finding secret scan pass. The local checkpoint commit is
identified in Git history; no sprint/tier/release acceptance is inferred.

[Checkpoint104](104-local-evidence-bundle.md) locally verifies the bounded MG-070
evidence bundle and original selected-fact integrity:1630 backend tests,50 analyst
browser cases with zero retries,309 clients, static/contracts/package/build and
fresh74-Python/536-web zero-advisory audits pass on unchanged509 source inputs.
The actual API/web reload passes13 readiness checks and an authenticated viewer
reads a typed mixed bundle from the preserved synthetic developer data. The first
49/1 browser failure is retained; its rate-limit rejection did not recur under
sanitized observation, so its exact budget cause remains MG-099. Final staged
checks and the checkpoint commit follow. MG-071-075, every retained feature and
all independent/provider/image/Zeek/load release gates remain open.

[Checkpoint103](103-positive-evidence-integrity.md) locally corrects selected
positive-evidence policy/port/type/TCP/state/reason contradictions while preserving
historical facts. Final132 native,50 analyst browser and309 client checks pass;
actual API/worker/web restoration passes all13 readiness checks without schema,
query, detector, contract or dependency changes. Earlier failures and unresolved
MG-099 resource/login variation remain recorded. Full release and retained scope
remain open; MG-070 local evidence bundle is next.

[Checkpoint102](102-postgresql-security-update.md) locally qualifies PostgreSQL18.7
and preserves all52 tables/520 original rows, role authority, database OID, named
volume/private files/stash and schema0020 during the actual33.40s developer
upgrade. All1437 backend,252 browser,309 client and fresh21-case capacity checks
pass; thirteen restored readiness checks and a completed worker sweep pass.
The original shared capacity failure, image507 findings and all retained release/
feature gates remain open. Next: confirmed shared-read MG-110, then MG-070.

[Checkpoint101](101-prolonged-postgresql-outage.md) runs eight real native
recovery cases in newly owned labeled PostgreSQL labs; each existing fixture
verifies image/port/volume ownership before fault and cleanup. All owned containers
and volumes are gone after acceptance. Developer/shared test DBs, schema0020,
API/worker/web3001, private configuration and user stash remain preserved. No
installation, migration/reset/reseed or production-policy change. All13 actual
post-run readiness checks pass in2.26s, AI disabled. Capacity collection4/1440 is
inventory only, with1436 deselected; no new full backend/Linux profile is claimed.

[Checkpoint100](100-safe-formatted-note-ui.md) pins react-markdown10.1.0 through
the locked pnpm workspace, preserving every prior direct pin. Registry integrity
matches the lock; the 536-dependency web audit has zero advisories. The existing
stopped isolated test container and missing developer API/worker/web tasks were
safely restored after host interruption. Developer schema0020, private files,
volumes and the configured http://127.0.0.1:3001 origin are preserved, without
migration/reset/reseed or unrelated application changes. All 13 actual restored
readiness checks pass in5.68s, with AI disabled. All309 clients, static/type/format,
production build26.95s and complete252 native cases pass. Full release remains.

[Checkpoint99](99-safe-note-format-api.md) explicitly migrates the verified local
developer database from0019 to0020 after full functional acceptance. All51 domain
tables' prior rows compare exactly; the original note remains plain and its
original canonical proof still matches. Only verified owned API/worker trees
were restarted, with AI disabled. All13 migrated readiness checks pass; public
readback proves76/67 operations and strict note representation/legacy omission.
Web3001, other app3000, private files and database volumes remain preserved.

[Checkpoint98](98-private-saved-filter-ui.md) restores existing Docker Desktop,
developer/test containers and only confirmed missing API/worker/web tasks after
they stopped between continuations. Schema remains0019_saved_filters, with no
migration/reset/reseed. The configured web origin stays3001; other apps on3000
are untouched. All13 observed readiness checks pass; private files/user stash
are preserved and external AI remains disabled. This is local evidence only.

[Checkpoint96](96-selected-metadata-csv-ui.md) restores the existing Docker engine
and only missing API/worker/configured web tasks after an environment stop.
The developer DB volume/private files remain unchanged, without migration/reset/
reseed; external AI stays disabled. Public local API readback proves all 71
operations and anonymous export HTTP401. All 13 actual doctor checks pass.
The complete isolated application suite passes 200 cases with zero retries and
owned cleanup; no authenticated test export is added to the developer DB.

[Checkpoint95](95-selected-metadata-csv-api.md) reuses pinned dependencies and
the existing isolated test Compose database. Thirteen initial and final local doctor checks pass. No developer DB reset, migration, reseed, private-file change or runtime
activation occurs. The long-lived local API has not been reloaded for the new
route; real ASGI/PostgreSQL tests cover its server contract. All 1,317 selected functional cases pass across recorded segments. UI delivery
remains pending; completed test jobs are terminal.

[Checkpoint94](94-reviewed-runtime-input-sbom.md) verifies the local SBOM command and unchanged
scanner/compiler inputs without installing dependencies or changing services.
All 93 scoped tests and 13 actual readiness checks pass. Schema red/green and
parseable byte-tampered evidence rejection are observed; no new image build,
vulnerability scan, DB/configuration change or runtime activation occurs.

[Checkpoint93](93-generated-input-component-catalog.md) verifies the extended collector in exact qualified
source c885fdcb with networking disabled, read-only/non-root execution and bounded
resources. All 79 scoped tests and 13 actual tool/API/schema/web checks pass.
No DB/configuration change, source rebuild or service restart occurs.

[Checkpoint92](92-compiler-header-attribution.md) verifies header attribution in exact qualified source
c885fdcb with networking disabled, non-root/read-only execution and bounded
resources. All 75 scoped tests and 13 actual tool/API/schema/web checks pass.
No DB reset, migration, reseed, package installation or service restart occurs.

[Checkpoint91](91-compile-input-provenance-and-retention.md) documents the
qualified-source collector and exact local three-image retention controls.
All 67 related cases and 13 actual local readiness checks pass without DB/private
configuration changes. The images remain inactive; managed/off-host and fresh-
machine reproduction and all remaining compiled/release gates stay open.

[Checkpoint90](90-locked-runtime-packaging.md) records the maintained locked
runtime generation/build commands and exact local qualified-source prerequisite.
All 65 scoped cases and 13 current doctor/service checks pass, without DB or
private-environment changes. The inactive image retains full scanner/compiled
inventory/advisory/artifact-retention and independent release gates.

[Checkpoint88](88-binpac-literal-bounds.md) includes the BinPAC source correction
and maintained release/ASan/guard regression in the source recipe. The preparer
now binds 22 local inputs and the same upstream archive. All 51 scoped tests/13
readiness checks pass; compilation/install pass but staging invocation fails. No app
dependency/origin/data changes or resets occur.

[Checkpoint87](87-source-repository-metadata.md) extends the maintained preparer
with checked repo-info.json generation. Two real preparations match archive and
metadata hashes; upstream collection and full Zeek configuration pass. The full
source build fails a BinPAC bounds diagnostic and remains unaccepted. All 51 scoped tests/13 local readiness
checks pass; app dependencies, origins and data remain unchanged.

[Checkpoint86](86-linked-source-build.md) corrects internal CAF regression paths
and initialization while preserving source/compiler/runtime pins and test cases.
Current source lock binds actual inputs; release/sanitizer-TU/negative probes,
45 scoped tests and all 13 local doctor/service checks pass. Full linked source
build and release acceptance remain open; no migration/reset/reseed is performed.

[Checkpoint85](85-maintained-zeek-source-build.md) provides maintained source
preparation and direct offline build commands using the checkpoint84 compiler.
The preparer checks 20 local inputs before acquisition; four actual preparations
produce identical source archives. Complete source linking/native/runtime and
release acceptance remain open. Native application pins and developer data stay
unchanged; the doctor passes its ten foundation/tool/config checks.

[Checkpoint84](84-ubuntu-compiler-remediation.md) supplies current compiler
reproduction commands: pinned Ubuntu 26.04, 139 Snapshot archives/222 installed
records, real native/hardening and negative checks. Compiler Python 3.14.4 is
separate from native app Python 3.13. Selected eight HIGH/full 261 findings remain;
this compiler is not accepted for release. Application startup/pins are unchanged.

[Checkpoint83](83-locked-zeek-build.md) documents the executable maintained
compiler build: checked generated recipe, pinned base/136 archives, 213 exact
installed records and offline native controls. First-use registry/Snapshot
downloads remain necessary; RUN steps are network-disabled. Compiler-image
Python/tools are separate from this Windows app environment. Full source/runtime
rebuild/SBOM/release and retained feature gates remain open. Compiler security
fails 172 HIGH/one CRITICAL; it remains a candidate for remediation and must not
be adopted for release builds. Full 214-component/640-finding SBOM is retained.

[Checkpoint82](82-util-linux-runtime-assessment.md) verifies a separate normal
package backport with private synthetic descriptor regression, original CLI
options, preserved SELinux/gettext and fresh installed-source provenance. No
namespace entry or cgroup migration executes. Existing profile8/doctor13 pass;
developer services/data and active pins remain unchanged. This local candidate
does not replace fresh-machine/locked build or full release requirements.

[Checkpoint81](81-embedded-sqlite-candidate.md) verifies a separate embedded
SQLite compiler/runtime candidate with actual nonroot/offline native and Zeek
reader probes. Private 16 MiB tmpfs files contain synthetic SQL only. Eight
existing profile tests and all 13 local service checks pass. Existing local
services, databases, setup and active dependency/runtime pins are preserved;
candidate evidence does not replace fresh-machine/maintained release gates.

[Checkpoint80](80-cares-source-remediation.md) records a separate local source-
built c-ares candidate and reproducible nonroot/offline native command. A private
16MiB executable tmpfs holds only the compiled probe; host source is read-only.
Normal package replacement, strict header parity and same-DB scans retain their
limits. Developer services and active runtime/CI/fixture/dependency pins do not
change; full maintained build and release remain required.

[Checkpoint79](79-current-acceptance-refresh.md) records actual1182 backend/
174 browser/21 resource and246 client passes, current static/contracts/build
and locked dependency audits. Only the verified owned web tree is stopped for
the production build; restored hidden launcher23256 serves configured3001.
API8000/worker and original developer/test DB identities are preserved with no
reset/migrate/seed. These are local results, not fresh-machine/remote release proof.

[Checkpoint77](77-libpcap-source-remediation.md) documents a scoped native regression
using an already-built local compiler image and fixed header-only input. It is not a
fresh-machine installer or runtime promotion. The normal fixed-library package and
strict parity pass locally; remaining component assessment and locked whole-source build
are still required. Keep the maintained developer setup below.

[Checkpoint76](76-zeek-runtime-distribution-candidate.md) assesses a separate Ubuntu
Zeek runtime experiment, not a supported developer installation or promoted sensor
image. Its zero selected HIGH/CRITICAL scan is insufficient: cross-vendor HIGH and other
SBOM findings, embedded assessment and reproducible build inputs remain open. Continue
using the maintained pinned setup below.

Historical checkpoint60 developer schema was **0018_workspace_settings**, from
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

Historical checkpoint40 additive migration was `0008_source_sessions`: [reviewed fixture source evidence](40-reviewed-source-sessions.md). It preserves the existing seed/credentials and adds no dependency. Exact reviewed catalog resources ship in the contracts wheel, rather than depending on a developer checkout path. After verified upgrade the normal loopback API was restarted as launcher 22520; readiness, live schema parity and authenticated catalog/register/retry/detail passed with the existing private synthetic sensor credential. Registration does not ingest events or update contact. Older checkpoint paragraphs below retain their historical evidence.

The [live workspace checkpoint](39-live-inventory-workspace.md) adds `pnpm test:app` / `python scripts/mg.py test-app`: a coordinator-owned random schema in the separate loopback test DB, current migrations/fictional seed, private ephemeral account delivery, loopback API and Next port 3100/separate build directory. Run `python scripts/mg.py infra-test-up` first. Production rejects the test proxy setting. Test services stop before only owned schema/files are removed; no developer data is reset. Traces/video and automatic failure screenshots are disabled for this credentialed suite. CI configures the same gate, but remote/Linux execution remains unverified. Normal API remains8000; web uses the configured WEB_ORIGIN (currently3001). The existing private lab seed is preserved.

Initial supported route: native Windows/PowerShell at this repository, Docker Desktop Linux engine, Node 24.22.2, pnpm 10.33.4, Python 3.13.18 and uv 0.13.7. WSL2 Ubuntu 26.04.1 is available for later sensor work. Existing global defaults are preserved; project Volta pins select Node locally. Dependencies resolve into committed `pnpm-lock.yaml` and `uv.lock`. Source evidence and actual checks are in [state](implementation-state.md).

Historical environment-verification image was `postgres:18.6@sha256:3a4264520e121176619f54ff867d12774bc81e95e7b84db58d63bccdb6144b81`. Current intended pins and qualified maintenance are recorded in [checkpoint102](102-postgresql-security-update.md); this old receipt is not an instruction to downgrade. Docker readiness and both API health endpoints were exercised successfully. `.env` is ignored and contains generated local-only secrets. Use `pnpm exec node --version` to confirm the script runtime: pnpm's launcher may report the user's global Node 22, while `useNodeVersion` selects 24.22.2 for project scripts.

ESLint 9.39.5 is temporarily retained because the current Next React/accessibility/import plugins do not declare ESLint 10 compatibility. This deprecated development-tool constraint is tracked as MG-105; it must be revisited before release. A moderate minimatch advisory found during setup was fixed with a narrow `@typescript-eslint/typescript-estree>minimatch` override to 11.0.1. Lint/types and the dependency scan were rerun; no known JavaScript vulnerabilities remained. Python locked dependencies also passed pip-audit. No scanner proves absence of vulnerabilities.

Secret scanning uses detect-secrets 1.5.0 on Git-tracked and nonignored source. It skips binary media/font/icon assets and narrowly filters pnpm's exact parsed SHA-512 integrity field plus four named SHA-256 field types in the exact reviewed `data/fixtures/zeek-9.0.1/manifest.json`. Negative tests reject unrelated paths, token keys, malformed digests and additional same-line content. Nonfunctional documentation placeholders and intentionally invalid test literals carry local comments. No entire source/lockfile or detector is disabled.

## Current local setup and validation

This is the current runbook; older checkpoint paragraphs elsewhere record
history. Supported host: native Windows/PowerShell and Docker Desktop Linux
engine. WSL is optional for this app route. Current schema is0020_note_formats,
from [checkpoint99](99-safe-note-format-api.md). The checked contract has76 total/
67 browser operations; no contract change is made by database maintenance.
No medical hardware, QNX image, cloud service or OpenAI API key is required.

| Prerequisite | Repository pin / use |
|---|---|
| Node.js |24.22.2, selected by project Volta/pnpm configuration|
| pnpm |10.33.4; frozen pnpm-lock.yaml|
| Python |3.13.18; .python-version and uv-managed runtime|
| uv |0.13.7; frozen uv.lock for all workspace packages|
| Docker Desktop |Linux engine/Compose; PostgreSQL18.7 pinned by digest; existing-data maintenance in checkpoint102|
| Git |Repository/checkpoint and source-secret inventory|
| Chromium |Install through the pinned Playwright CLI for browser tests|

Inspect actual API/web/worker liveness and run the doctor before starting
duplicate processes. Open WEB_ORIGIN from the local .env, currently
http://127.0.0.1:3001 on this workstation. Consult the state ledger during maintenance.
For a fresh checkout/install, first install Git, Docker Desktop, the pinned Node/
pnpm and a Python bootstrap interpreter from official distributions. Project-local
uv can be installed without replacing global tools:

```powershell
Set-Location D:\personal\apps\mediguard
python -m pip install --target .tools/uv uv==0.13.7
pnpm install --frozen-lockfile
.tools/uv/bin/uv.exe sync --locked --all-packages
.venv/Scripts/python.exe scripts/bootstrap_env.py
.venv/Scripts/python.exe scripts/mg.py infra-up
.venv/Scripts/python.exe scripts/mg.py db-migrate
.venv/Scripts/python.exe scripts/mg.py seed-demo
```

For an existing populated database, follow the encrypted backup, qualified
rehearsal and data-preserving image-maintenance procedure in
[checkpoint102](102-postgresql-security-update.md) before replacing its container.
The fresh-install commands above do not replace that maintenance procedure.

Skip reinstalling project uv when it already exists. uv sync installs the pinned
Python runtime when required and all Python packages/dev checks; frozen pnpm
install supplies the web/client/browser tooling. Do not hand-install individual
FastAPI/React dependencies or regenerate lockfiles to get started. No virtualenv
activation or execution-policy change is necessary with these explicit paths.

Bootstrap preserves an existing ignored .env and creates random local secrets
only when absent. Seed is explicit/idempotent, preserves operator changes and
privately delivers accounts to data/generated/local-demo/credentials.json.
Tenant: synthetic-lab. Users: admin, analyst, viewer, each with its own password.
Read that file privately in your editor; do not paste its contents into chat/logs
or commit it. The seed adds fictional inventory/configuration, not fake alerts.
Keep AI_ENABLED=false. Migrate an existing running checkout only after stopping
its API/worker; restart both after upgrade. Never reset a volume for setup.

For the requested future Gemini integration, the ignored repository-root .env
has a GEMINI_API_KEY entry. Enter a key supplied specifically for MediGuard
privately in that file; an existing entry is preserved. Fresh bootstrap and
.env.example include an empty entry. Keep AI_ENABLED=false: this is a reserved
server-side credential slot, not a working provider adapter. No key is loaded
into API settings/responses/browser code and no Gemini request is made by this
configuration change. See [AI boundaries](13-ai-safety.md) before enablement.

Run each of these in a separate terminal at the repository root:

```powershell
# Terminal1: API
.venv/Scripts/python.exe scripts/mg.py api
# Terminal2: continuous durable worker
.venv/Scripts/python.exe scripts/mg.py worker-follow
# Terminal3: web
.venv/Scripts/python.exe scripts/mg.py web
```

Web uses WEB_ORIGIN from .env: fresh default http://127.0.0.1:3000, currently
http://127.0.0.1:3001 on this workstation to preserve another listener. Choose a
free HTTP loopback port1024..65535 before starting services. The web task binds
that port explicitly; a conflict fails rather than selecting another origin.
Restart owned API/worker/web after changing the origin so CSRF and browser
requests agree. API remains http://127.0.0.1:8000; developer DB loopback5432.
Direct pnpm dev uses Next defaults; use the maintained mg.py web task with a
custom WEB_ORIGIN. See [configured startup](78-configured-local-startup.md).
Check actual health/schema/toolchain with:

```powershell
.venv/Scripts/python.exe scripts/doctor.py --services
pnpm exec node --version
```

Current health/ready requires schema0020_note_formats and returns503 for missing/
wrong schema. Readiness is a schema/dependency check, not image-security, clinical
or release acceptance; the separate runtime-version test and image review remain.
The web proxies /api/v1 to the API. Continuous worker is required for queued
results and sensor timers; the finite worker task only drains currently due work.
To exercise the reviewed synthetic path while API/worker run:

```powershell
.venv/Scripts/python.exe -m mediguard_forwarder --fixture metadata-v1-normal
.venv/Scripts/python.exe -m mediguard_forwarder --fixture metadata-v1-new-peer
.venv/Scripts/python.exe -m mediguard_forwarder --fixture metadata-v1-failures
```

The forwarder defaults to loopback API port8000. With an intentionally configured
local API on another port, --api-port accepts only1..65535; host remains127.0.0.1.
A persisted checkpoint stays bound to its original origin and rejects a changed
port before sending requests. No remote-host, token or input-file CLI option is
added. Keep separate owned source state for independently configured workspaces.

These are hand-authored metadata fixtures, not capture/device traffic. Normal
seed baseline and active human configuration determine signals; no clinical
interpretation follows. Retrying the same reviewed source preserves identities.
The UI provides inventory/mappings/sensors/baselines, events, alerts/evidence,
human incidents/notes/status, users/audit/settings with role restrictions.

## Tests you can run

Start the separate disposable test DB; tests reject the developer DB/user and
create/remove owned random schemas. Existing developer storage is preserved.

```powershell
.venv/Scripts/python.exe scripts/mg.py infra-test-up
pnpm exec playwright install chromium
.venv/Scripts/python.exe scripts/mg.py test-db
pnpm test:client
pnpm test:ui
pnpm test:app
.venv/Scripts/python.exe scripts/mg.py lint
pnpm format:check
pnpm api:check
pnpm build
```

The last complete functional backend gate passes 1138 cases in 44m46s, including
all 11 then-current TCP/process cases ([checkpoint70](70-api-worker-process-recovery.md)).
Current collection is1158 functional plus four resource-profile cases (two
throughput/latency, two disk-full) out of1162. Prior scoped
[checkpoint71](71-inflight-api-recovery-and-local-handoff.md) passes 75 relevant
Linux recovery/forwarder cases in 3m21s. Native Windows has 11 passes in the initial
run and two corrected CLI passes in 14m45s after reproducing setup timeouts.
This is composed scoped acceptance, not a new complete functional gate. Host
load and Windows private-file permission verification affect test runtime.
Ordinary test may skip PostgreSQL without test configuration; test-db requires
it. Do not interpret a skipped database run as complete acceptance.

Two performance cases retain their separate required pinned Linux
profile. Historical checkpoint68 passes19 catalogue/performance cases in1m47s,
with unchanged original workload/rate/latency targets. The current extended
profile adds two real disk-full cases and is recorded below; process recovery
alone does not establish throughput or storage acceptance.
The172-journey application browser gate has prior passing local evidence.
Application browser tests own a separate API/schema/web port3100 and preserve
the developer app. Full backend/browser checks take minutes to tens of minutes;
these are separate gates, not unit-only smoke tests.

For a quicker real TCP/replay check:

```powershell
.tools/uv/bin/uv.exe run --locked --all-packages pytest tests/integration/test_forwarder_tcp.py --require-postgres -q
```

The [database-crash journeys](74-inflight-postgresql-recovery.md) run on the host
with Docker available and the exact Compose PostgreSQL image already present:

```powershell
.tools/uv/bin/uv.exe run --locked --all-packages pytest tests/integration/test_database_recovery.py --require-postgres -q
```

They create fresh labelled databases/volumes with explicit temporary loopback
ports, fault only those owned containers, and remove only their own resources.
They preserve the developer/shared test databases. A required run fails when
Docker is unavailable. Linux regression containers without Docker control run
the existing process journeys separately; they do not prove this crash gate.
The current four native committed/in-flight combinations pass in12m58s;
75 shared-process/forwarder Linux regressions pass separately in4m04s. The
in-flight cases require actual CLI retry failure/pending retention, zero partial
admission, unchanged audit and same-API/session original-batch retry. These are
scoped checks, not a new full backend/browser/capacity/release run.

Run the capacity/storage image/owned-DB recipe in
[checkpoint65](65-synthetic-pipeline-capacity.md) separately without concurrent
heavy tests. Both repeated1000-record cases must meet the original>=20 records/s
and<=5s conservative post-commit bounds. Its explicit4MiB /spool tmpfs also runs
the two required [real disk-full CLI cases](75-forwarder-disk-full-recovery.md).
Keep that mount; the guard fails closed without it and never fills host storage.
The current21-case profile passes129.17s, with22.878/22.713 records/s and max
3.160/3.488s. This qualifies only the documented ready
Linux ASGI/PostgreSQL/four-worker profile, not native/live/production capacity.
infra-test-down stops the test service; infra-down stops developer PostgreSQL.
Both preserve developer volumes. Ctrl+C stops foreground API/worker/web tasks.

## Dependencies and security checks

Python workspace dependencies: FastAPI/Pydantic, SQLAlchemy/Alembic, psycopg,
Argon2 and Uvicorn; Forwarder uses HTTPX. Web: Next.js/React/TypeScript,
TanStack Query and Hugeicons. Test tooling: pytest, Ruff/mypy, Node's built-in
client tests, Playwright/Axe and detect-secrets. Exact transitive versions/hashes
come from the committed lockfiles, not manually selected installations.

```powershell
New-Item -ItemType Directory -Force artifacts | Out-Null
.tools/uv/bin/uv.exe run --locked python scripts/check_secrets.py
.tools/uv/bin/uv.exe export --locked --all-packages --no-emit-workspace --format requirements-txt --output-file artifacts/python-requirements.txt
.tools/uv/bin/uv.exe run --locked pip-audit --no-deps --disable-pip --require-hashes -r artifacts/python-requirements.txt
pnpm audit --audit-level=high
```

These are source/dependency gates; image scanning is separate. Zeek is optional
for the reviewed fixture app workflow. Its pinned header-only verification uses
fixed constructed headers, not an interface/external-capture CLI. The current
[image assessment](72-minimal-zeek-source-candidate.md) still fails: the current
same-DB comparison reports original221 HIGH/8 CRITICAL, separate source-built
candidate54 HIGH/0 CRITICAL. The candidate passes strict header parity but remains
unactivated; no runtime release/payload/live acceptance is implied. Remote
CI/fresh-machine/independent/managed recovery and retained P1/P2 work remain.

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
