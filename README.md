# MediGuard

Agentless network monitoring and human investigation, using synthetic network metadata.

The local application includes a light Hugeicons dashboard, role-based login,
inventory and static mappings, sensor administration, historical baselines,
deterministic detections, original alert evidence, human investigations and
audited administration. Full release acceptance and retained P1/P2 work remain
open. See the [sprint status](docs/21-sprint-plan.md) and
[implementation evidence](docs/implementation-state.md).

Current local acceptance:1182 backend,174 desktop/mobile browser,21 isolated
resource and246 client cases pass after a baseline loading correction. See
[checkpoint79](docs/79-current-acceptance-refresh.md) for actual evidence and
remaining release/retained-feature gates.

## Start here

Use the [end-to-end testing guide](docs/e2e-testing-guide.md) to walk through
the running demo and test state-changing features in a disposable lab.

The supported local route is Windows/PowerShell with Docker Desktop's Linux
engine. Pins: Node 24.22.2, pnpm 10.33.4, Python 3.13.18 and uv 0.13.7. PostgreSQL 18.6
is digest-pinned in Compose. Frozen installs supply the application and test
dependencies; no medical hardware, cloud account or OpenAI key is required.

For this existing workstation, first run the doctor and open the WEB_ORIGIN
configured in .env, currently http://127.0.0.1:3001. Do not launch duplicate
services or stop another project's listener. For a fresh checkout,
install Git, Docker Desktop, the pinned Node/pnpm and a Python bootstrap
interpreter, then run:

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

Skip the uv installation if it already exists. On an existing running checkout,
stop API/worker before explicit migration and restart them afterwards. Bootstrap
preserves existing configuration; seed is idempotent and preserves operator
changes. Read the generated admin/analyst/viewer passwords privately in
data/generated/local-demo/credentials.json. Tenant: synthetic-lab. Keep that file
and .env out of Git and shared logs. Keep AI_ENABLED=false; never use credentials
from another repository or global credential stores.

Start each service in a separate terminal at the repository root:

```powershell
.venv/Scripts/python.exe scripts/mg.py api
.venv/Scripts/python.exe scripts/mg.py worker-follow
.venv/Scripts/python.exe scripts/mg.py web
```

The web task uses WEB_ORIGIN (fresh default http://127.0.0.1:3000); choose a free
HTTP loopback port before startup. It fails on a port conflict instead of moving
to another origin. API: http://127.0.0.1:8000. The continuous worker
processes queued detections and sensor timers. Verify readiness, then send the
reviewed synthetic metadata fixtures while the services run:

```powershell
.venv/Scripts/python.exe scripts/doctor.py --services
.venv/Scripts/python.exe -m mediguard_forwarder --fixture metadata-v1-normal
.venv/Scripts/python.exe -m mediguard_forwarder --fixture metadata-v1-new-peer
.venv/Scripts/python.exe -m mediguard_forwarder --fixture metadata-v1-failures
```

These inputs are hand-authored metadata, not device traffic. Normal baseline
configuration determines the investigative signals. Replaying preserves original
identities. The [maintained environment guide](docs/29-environment-verification.md)
has dependency audits, troubleshooting, exact capacity instructions and limits.

## Run checks locally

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

test-db requires the separate mediguard_test database on loopback port 55432 and
owns random schemas. It preserves the developer database on port 5432. test:ui checks the
reference/transport UI; test:app runs real authenticated API/PostgreSQL/browser
journeys with Axe accessibility checks and separate services. The complete
functional gate takes tens of minutes; it excludes the separately required
[pinned Linux resource gate](docs/65-synthetic-pipeline-capacity.md), which keeps
the original throughput/latency checks and adds real disk-full CLI recovery on
a bounded private tmpfs. Ordinary
test can skip unavailable PostgreSQL, so use test-db for acceptance.

Next work includes remaining native/resilience/release acceptance, Zeek image
security remediation and the full retained feature ledger. Zeek capture/payload,
external AI and production enablement keep their existing gates. A healthy local
demo is not production or regulatory acceptance.

## Project records

Current execution record: [repository audit](docs/27-repository-audit-and-plan.md), [dependency roadmap and full feature ledger](docs/28-implementation-roadmap.md), and [implementation state](docs/implementation-state.md). The supplied pack started without application code; completion claims require recorded runtime evidence. The active MediGuard mockup will be separate from the preserved Mediq reference.

Current evidence: [authentication/users](docs/33-authentication-and-access.md), [inventory/source-time identity](docs/34-inventory-and-static-identity.md), [sensor credentials/heartbeat](docs/35-sensor-credentials-and-heartbeat.md), [synthetic seed](docs/36-demo-seed.md), [baseline approvals/history](docs/37-baseline-publication.md), [generated transport](docs/38-browser-contract-and-client.md), [live login/inventory UI](docs/39-live-inventory-workspace.md), [reviewed metadata ingestion](docs/42-durable-metadata-ingestion.md), [deterministic evaluation](docs/45-durable-network-evaluation.md), [human workflows](docs/51-human-investigation-workflow.md) and the [analyst workspace](docs/53-analyst-workspace.md). Administration workspaces have local evidence in the implementation state. Complete combined native/scenario/release acceptance and all retained P1/P2 commitments remain required. After migration, explicit `python scripts/mg.py seed-demo` privately delivers local credentials and three fictional profiles/policies; it never resets operator changes.

Verification uses `python scripts/mg.py test-db` for the complete functional backend and the separate [pinned capacity profile](docs/65-synthetic-pipeline-capacity.md) for the original throughput/latency gates. Both are required alongside browser/build/security checks; a functional-only result does not establish performance or release readiness.

1. Read `AGENTS.md`.
2. Read `docs/00-product-charter.md`, `docs/01-product-scope.md` and `docs/04-architecture.md`.
3. Set up the developer machine and repository using `docs/05-environment-setup.md`; follow the CI baseline in `docs/26-ci-cd-and-quality-gates.md`.
4. Review `docs/02-requirements-and-acceptance.md`, `docs/06-data-contracts.md` and `docs/19-api-surface.md` before implementing APIs.
5. Follow `docs/21-sprint-plan.md` in order. Sprints are delivery phases, not calendar commitments.
6. Keep `docs/22-issue-backlog.md`, ADRs, traceability and risk records current.

## Decisions already made

- **Agentless MVP:** no QNX-side agent or changes to device images.
- **Network metadata only:** Zeek is the primary sensor engine. Do not write a packet parser or retain packet payloads.
- **No process visibility:** passive network monitoring cannot identify which process created a connection. Do not claim PID/process/filesystem telemetry.
- **Synthetic lab data:** demo and automated tests use fictional device profiles and benign synthetic traffic only. No production hospital captures or real patient traffic.
- **Deterministic first:** severity and detection facts come from versioned rules. An LLM, if enabled, can explain evidence and propose safe read-only checks, but cannot set severity or take actions.
- **No control plane:** no remote device configuration, blocking, isolation, reboot or clinical recommendations.
- **Non-clinical prototype:** cybersecurity monitoring/analytics only; not a diagnosis, treatment, clinical alarm or clinical decision system. This is product intent, not a legal classification opinion.

## Recommended stack

- Web: Next.js App Router, React, TypeScript, pnpm, TanStack Query and an accessible component system.
- API: Python, FastAPI, Pydantic, SQLAlchemy, Alembic.
- Database: PostgreSQL.
- Sensor: Zeek `conn.log` JSON; DNS logging disabled until privacy review.
- Forwarder: small Python process that tails Zeek JSONL and sends idempotent batches.
- Simulator: Python scenario runner for isolated lab traffic and deterministic fixtures.
- Runtime: Docker Compose for local dependencies; Linux host/VM for live capture; PCAP replay for portable demos and CI.
- Tests: pytest, Node client tests, Playwright/Axe, API integration and detection scenarios.

If a repository already exists, Codex must inspect it before changing stack choices. Preserve working conventions unless an ADR approves a change.

## Proposed repository map

```text
mediguard/
├── AGENTS.md
├── README.md
├── apps/{web,api,forwarder,simulator}/
├── packages/{contracts,runtime,detection-rules}/
├── infra/{compose,zeek}/
├── data/fixtures/           # synthetic PCAP/Zeek JSON only
├── data/generated/          # ignored runtime output
├── docs/                    # product, architecture, security, compliance
├── tests/                   # cross-service integration/scenario tests
└── scripts/                 # setup, lint, test, demo commands
```

## Source of truth

`python scripts/mg.py forwarder` now runs the [reviewed fixture forwarder](docs/44-reviewed-forwarder.md)
against the local API using the existing protected synthetic sensor bundle. It
persists pending identities/checkpoints and hash-only quarantine, recovers retries
and completes the finite reviewed source. Its separate wheel does not depend on
the API/database stack. It accepts no arbitrary capture/file argument; native/live
source and release gates remain open. Install all workspace packages with
`uv sync --locked --all-packages` after checkout updates.

After migration, `python scripts/mg.py worker` runs the finite
[durable network worker](docs/45-durable-network-evaluation.md). NET-001/002/003
use stored historical policy and atomically persist real results/evidence.
[NET-003 windows](docs/46-net003-event-time-windows.md) add admission-time lateness,
late-anchor promotion, positive snapshots and final fixture watermarks.
[SYS-001 visibility](docs/47-durable-sensor-visibility.md) adds durable sensor gap/
recovery episodes and independent human investigation records. Use
`python scripts/mg.py worker-follow` to continuously process bounded tenant pages,
due timers and receipt jobs with fair queue rotation and outage backoff. The finite
`worker` command reports outstanding/failed work and scheduled future timers.
Full workflow/scenario/capacity/release and the retained feature ledger remain open.

[Normalized event metadata](docs/48-normalized-event-read-api.md) now has
analyst/admin-only list/detail with exact counters/timestamps, historical identity
and bounded scoped pagination. Viewer cannot read raw metadata. Alert/incident
evidence and the manual human workflow are integrated in the analyst workspace;
complete combined lifecycle/release acceptance remains required.

`python scripts/mg.py zeek-verify` runs the [header-only Zeek exercise](docs/41-zeek-header-verification.md), with an exact image/profile, generated inputs and native metadata fixtures. `zeek-replay` is its alias; it does not ingest events or accept an external PCAP/interface. Payload-probe authorization and the failed image vulnerability scan remain gates; live/PCAP source registration stays disabled. These checks do not establish runtime release readiness.

The generated browser API contract and transport are recorded in [MG-106 evidence](docs/38-browser-contract-and-client.md). After reviewed API changes run `pnpm api:generate`; `pnpm api:check` verifies drift without changing files and gates the production web build. `pnpm test:client` runs runtime, intent and negative type checks. The [analyst workspace](docs/53-analyst-workspace.md) connects overview, inventory/peers, events, original alert evidence and human investigations to the actual API. `pnpm test:app` owns an isolated synthetic PostgreSQL/API/browser lab with real reviewed scenarios and per-journey identities under unchanged production limits. Remaining implementation and release work stay tracked in [state](docs/implementation-state.md).

- Scope and MVP: `docs/01-product-scope.md`, `docs/23-mvp-deliverables.md`
- Requirements: `docs/02-requirements-and-acceptance.md`
- Architecture and environment: `docs/04-architecture.md`, `docs/05-environment-setup.md`
- Data/detection: `docs/06-data-contracts.md`, `docs/07-detection-and-correlation.md`, `docs/08-sensor-zeek.md`
- Security/privacy/risk: `docs/10-security-threat-model.md`, `docs/11-privacy-data-classification.md`, `docs/12-risk-register.md`, `docs/13-ai-safety.md`
- Compliance: `docs/14-compliance-and-standards.md`
- Delivery: `docs/21-sprint-plan.md`, `docs/22-issue-backlog.md`, `docs/26-ci-cd-and-quality-gates.md`
- ADRs: `docs/adr/`

Any change to scope, trust boundaries, data collected, persistence, detection semantics, external egress or deployment topology requires an ADR/update. A passive sensor sees only traffic reaching its capture point; missing traffic is not proof of safety, compromise or device health.
