# 05 — Project Environment Setup

This is the developer baseline. Pin exact tool/container versions in lockfiles and CI after validating them. Never use floating `latest` tags.

## 1. Recommended Windows environment

- Windows 11 with WSL2.
- Ubuntu 24.04 LTS inside WSL2.
- Docker Desktop with WSL integration enabled for that distro.
- VS Code/Codex connected to WSL.
- Git installed/configured inside WSL.

Keep the repository under `~/src/mediguard`, not under `/mnt/c`, for dependency-tree performance and Linux file permissions.

## 2. Linux/macOS environment

Use a current supported Linux distribution or macOS, Git, Docker Engine/Desktop with Compose v2, Node.js Active LTS (minimum major 22), pnpm via Corepack, Python 3.12+ and `uv`. Live packet capture is easiest on Linux. On macOS/Windows Docker Desktop, use PCAP replay unless live capture is explicitly tested.

## 3. Toolchain baseline

| Tool | Baseline | Pinning rule |
|---|---|---|
| Node.js | Active LTS, minimum 22 | Pin major in `.nvmrc`/Volta and CI |
| pnpm | Selected stable major | Pin `packageManager` in root `package.json` |
| Python | 3.12+ supported by dependencies | Pin via `.python-version` |
| uv | Current stable | Pin in setup docs/CI image |
| PostgreSQL | Stable supported major | Pin Docker major and digest for release |
| Zeek | Exact validated release | Pin version/image digest; record `zeek --version` |
| Docker Compose | Compose v2 | Pin CI environment where practical |

Codex must verify current upstream support before upgrades and update lockfiles, CI and setup docs together.

## 4. Suggested bootstrap

First inspect repository state. Only if it is truly empty:

### Frontend
1. Install Node LTS and enable Corepack.
2. Initialize a pnpm workspace.
3. Create `apps/web` with official Next.js CLI, TypeScript and App Router.
4. Add TanStack Query, accessible component system, lint/format, Vitest and Playwright.
5. Pin versions and commit `pnpm-lock.yaml`.

### Backend
1. Create `apps/api` with `pyproject.toml` managed by `uv`.
2. Add FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, psycopg, password hashing dependencies.
3. Add pytest, Ruff and static type checker.
4. Pin Python/dependencies with lockfile.

### Forwarder and simulator
Use separate Python projects or a clearly defined Python workspace. Keep contracts shared through explicit packages. Do not add Scapy to production sensor path; any fixture-generation tool must be license-reviewed. Prefer reviewed synthetic fixtures.

## 5. `.env.example` baseline

```dotenv
APP_ENV=development
APP_NAME=MediGuard
APP_BASE_URL=http://localhost:3000
API_BASE_URL=http://localhost:8000
LOG_LEVEL=INFO
DATABASE_URL=postgresql+psycopg://mediguard:change-me-local-only@localhost:5432/mediguard # pragma: allowlist secret -- nonfunctional placeholder
SESSION_SECRET=replace-with-generated-random-secret
SESSION_COOKIE_SECURE=false
ACCESS_TOKEN_TTL_MINUTES=30
SENSOR_TOKEN_PEPPER=replace-with-generated-random-secret
SENSOR_MAX_BATCH_SIZE=500
SENSOR_MAX_BODY_BYTES=1048576
SENSOR_HEARTBEAT_STALE_SECONDS=180
ZEEK_JSON_LOG_DIR=./data/generated/zeek
ZEEK_LOG_TYPES=conn
FORWARDER_SENSOR_TOKEN=replace-with-one-time-issued-token
FORWARDER_BATCH_SIZE=100
FORWARDER_POLL_SECONDS=1
FORWARDER_CHECKPOINT_PATH=./data/generated/forwarder-checkpoint.json
DEMO_MODE=true
DEMO_SEED=true
DEMO_TENANT_SLUG=demo-clinic
AI_ENABLED=false
AI_PROVIDER=
AI_MODEL=
AI_API_KEY=
AI_MAX_EVIDENCE_EVENTS=50
AI_PSEUDONYMIZE_IDENTIFIERS=true
```

Create `.env.example` with placeholders only; `.env` must be ignored. Exact names may change during implementation but settings docs and runtime validation must remain synchronized. Fail startup safely when required values are missing; never log secrets.

## 6. Standard local command interface

Implement these in a Makefile/package scripts and do not document them as working until they exist:

```bash
make doctor       # verify toolchain and Docker
make infra-up     # start PostgreSQL/dependencies
make db-migrate   # apply Alembic migrations
make seed-demo    # seed synthetic tenant/users/devices/sensor/baselines
make dev          # start API and web
make zeek-replay  # process synthetic PCAP/fixture
make forwarder    # send Zeek JSONL to API
make test         # fast tests
make test-e2e     # Playwright + integration scenarios
make lint         # formatting/lint/type checks
make infra-down   # stop services; preserve volumes unless reset selected
```

Add `make help`. Destructive reset commands must print the target DB and require explicit confirmation before dropping schemas/volumes.

## 7. Zeek modes

**Portable replay — default:** process a synthetic `data/fixtures` PCAP with pinned Zeek, JSON logging enabled, output to ignored `data/generated`, then run forwarder. If no synthetic PCAP is ready, use a deterministic synthetic Zeek JSONL fixture for API/detection integration and label it as fixture replay, not live Zeek.

**Isolated live capture — optional:** dedicated Linux host/VM or controlled isolated network; capture only on intended interface; confirm packets visible before debugging detections; no hospital network or general host traffic; document VLAN/subnet scope, capture point, clock source, capture window and known drops.

## 8. WSL2 checks

Confirm WSL2/Ubuntu, Docker Desktop WSL integration, `docker version`, `docker compose version`; repo resides in Linux home; `.gitattributes` enforces line endings; live capture is not the default.

## 9. Database safety

Use separate local/dev/test DBs. Never seed production. Use stable fixture IDs. Migrations are the only schema evolution path. Do not reset/drop volumes without explicit confirmation.

## 10. Environment DoD

- [ ] Tool versions verified/pinned.
- [ ] `.env.example` matches settings model and `.env` is ignored.
- [ ] PostgreSQL health check passes.
- [ ] Migrations and synthetic seed succeed.
- [ ] API/web health checks load.
- [ ] Synthetic Zeek/fixture replay ingests.
- [ ] Duplicate replay creates no duplicate event/alert.
- [ ] Lint, unit, integration and build checks pass.
- [ ] No real identifiers, PHI, secrets or real captures in repository.

## 11. First-time machine setup checklist

### Windows 11 + WSL2

Run in an elevated PowerShell terminal if WSL is not already installed:

```powershell
wsl --install -d Ubuntu-24.04
wsl --update
wsl --status
```

Restart if Windows requests it, open Ubuntu, create the Linux user, then inside Ubuntu:

```bash
sudo apt update
sudo apt install -y build-essential ca-certificates curl git jq make openssl unzip zip
```

Install Docker Desktop using its official installer, enable the WSL2 engine, and enable integration for the Ubuntu-24.04 distribution. Verify from the Ubuntu terminal:

```bash
docker version
docker compose version
git --version
```

Clone the repository under the Linux home directory (for example `~/src/mediguard`). Do not put the active pnpm workspace under `/mnt/c`; Windows-mounted filesystems can cause slow dependency installs and permission/line-ending problems. Open the Linux path in VS Code/Codex using the WSL remote environment.

### Linux

Install Git, Docker Engine and the Docker Compose v2 plugin using the distribution's official package instructions. Add the developer to the Docker group only if the organisation accepts the security implications; otherwise use the platform's approved rootless Docker or `sudo` workflow. Install build tools, `curl`, `jq`, `make`, `openssl`, and `unzip` from the distribution package manager.

### macOS

Install Git, Docker Desktop and its Compose v2 support using official installers. Use PCAP replay as the default sensor exercise. Do not assume that a Docker Desktop VM can access a host interface or promiscuous capture in the same way as a Linux machine.

## 12. Repository bootstrap sequence

Codex must perform the repository audit first. For a genuinely empty repository, use this order:

1. Create the root `AGENTS.md`, README, `.gitignore`, `.gitattributes`, `.editorconfig`, `.nvmrc`, `.python-version`, root `package.json`, `pnpm-workspace.yaml`, and Python project metadata.
2. Pin the selected Node and pnpm versions. Enable Corepack, then activate the exact pnpm version selected in `package.json`; do not use an unpinned `latest` command in setup scripts.
3. Create the Next.js app through the official CLI and preserve the generated scripts/configuration unless a documented decision changes them.
4. Create the FastAPI project with `uv`; select a Python 3.12+ interpreter supported by the chosen dependency set and lock it.
5. Add PostgreSQL Compose configuration and health checks. Keep database credentials local-development-only.
6. Add Alembic, the initial schema, deterministic demo seed and separate test database configuration.
7. Add API/web health endpoints, then CI and the `make` command interface.
8. Add Zeek only after selecting and recording an exact version/image digest. Implement the JSONL fixture path first, then PCAP replay, then optional live capture.

Do not scaffold every app and dependency in one unreviewed generator command. Commit the smallest working baseline and verify it before proceeding.

## 13. First clone / first run procedure

The following is the intended operator sequence. The commands become executable project commands only after Codex implements them and verifies them:

```bash
git clone <repository-url> mediguard
cd mediguard
cp .env.example .env
# Replace local-only placeholder secrets before starting services.
make doctor
make infra-up
make db-migrate
make seed-demo
make dev
```

Generate local secret values with a cryptographically secure generator (for example `openssl rand -hex 32`) and place them only in `.env`. Do not use the example values outside an isolated local environment. Never paste real secrets into Codex prompts, issue trackers, screenshots or commits.

Expected local services (ports are defaults to confirm in Compose/API configuration):

| Service | Default address | Purpose |
|---|---|---|
| Web | `http://localhost:3000` | Analyst UI |
| API | `http://localhost:8000` | REST API and OpenAPI |
| API health | `http://localhost:8000/health/live` | Process health |
| API readiness | `http://localhost:8000/health/ready` | DB/dependency readiness |
| PostgreSQL | `localhost:5432` | Local persistence only |

Do not expose PostgreSQL publicly. Do not use real hospital hostnames, production IPs, patient identifiers or device captures in `.env`, fixtures, logs or screenshots.

## 14. Zeek installation and capture safety

- Prefer a pinned, reviewed Zeek container or package for PCAP replay. Record its exact version, image digest/package source and license in `docs/08-sensor-zeek.md` and the SBOM.
- Mount PCAP input read-only and write logs only under ignored `data/generated/`.
- Do not run with `--privileged` simply to make a demo work. Add only the minimum network capabilities required for a separately approved live-capture profile.
- Keep live capture disabled by default. An explicit environment setting and operator confirmation should be required to enable it.
- Only capture traffic on an isolated lab interface/subnet for which the operator has authorization. Never capture a hospital or corporate network as part of setup or demo preparation.
- If the host/VM cannot observe intended traffic, use PCAP replay or deterministic Zeek JSON fixtures. Do not widen capture scope to troubleshoot visibility.

## 15. Local environment troubleshooting

| Symptom | Check | Safe response |
|---|---|---|
| Docker unavailable in WSL | Docker Desktop WSL integration and daemon status | Fix integration; do not install a second competing daemon without deciding the supported topology |
| PostgreSQL readiness fails | Compose logs, port collision, volume permissions, `DATABASE_URL` | Inspect local state; do not delete volumes as a first response |
| pnpm install behaves inconsistently | Node/pnpm pins, lockfile, repo filesystem location | Use the pinned versions and `pnpm install --frozen-lockfile`; do not delete lockfiles |
| Python dependency drift | `.python-version`, `uv.lock`, uv version | Run locked sync; update dependencies only in a reviewed change |
| No Zeek records | Zeek version/config, input PCAP, log path, JSON mode | Test a known fixture; clearly label fixture mode rather than claiming live capture |
| Forwarder replays old records | Checkpoint path, rotation handling, source UID | Inspect checkpoint and idempotency logs; do not clear production state |
| Duplicate events after restart | Unique key and transactional checkpoint order | Fix ingestion correctness before replaying scenarios |
| Timestamps appear out of order | Host clock, event timestamp and server receive time | Preserve both timestamps and flag clock uncertainty; never silently rewrite source time |

## 16. Environment support policy

The MVP officially supports the tested developer path recorded in CI and this document. Other host OS versions may work but are not supported until verified. A successful PCAP replay is the portable acceptance path; live capture is an optional lab capability and must have a separate verification record.

## 17. Current authentication configuration

The verified native Windows commands and migration head are maintained in [environment verification](29-environment-verification.md). Set `WEB_ORIGIN` to the exact browser origin (default `http://127.0.0.1:3000`), `API_ALLOWED_HOSTS` to a JSON list of explicit API hostnames and `SESSION_TTL_SECONDS` to the absolute lifetime (default 1800). Existing generated `.env` files are preserved; these defaults also work when the new keys are absent. Secure cookies are disabled only for loopback development; demo/production requires HTTPS and Secure cookies. The local launcher disables proxy-header trust and raw Uvicorn access logs. Deployment TLS/proxy attribution remains a separate unverified gate. No default account is installed; deterministic seed and browser login UI are next implementation work. Never invent or publish shared credentials.
