# 05 - Project environment setup

[Checkpoint164](164-investigation-retirement-local-promotion.md) records the current developer schema `0030_investigation_erasure` at implementation revision `33b50b4`. All 13 local readiness checks passed. The investigation retirement period is disabled.

[Checkpoint94](94-reviewed-runtime-input-sbom.md) adds the existing-evidence SBOM command, requiring
no new dependency or service. It produces a schema-valid CycloneDX artifact with
141 components/25 nested files and all 12 scanner findings intact. All 93 related
cases and 13 readiness checks pass; complete advisory/release gates remain.

[Checkpoint93](93-generated-input-component-catalog.md) extends the existing qualified-image collector with
observed project mappings for all 1,042 generated inputs and exact source/version/
vendored identities. All 79 related cases and 13 local readiness checks pass.
No dependency installation or runtime activation; full SBOM/release gates remain.

[Checkpoint92](92-compiler-header-attribution.md) extends the qualified-image collector with actual system
package ownership and exact source/generated header matches. All 75 scoped cases
and 13 readiness checks pass. No tool installation, runtime activation or private
configuration change is needed; complete embedded SBOM/release gates remain.

[Checkpoint91](91-compile-input-provenance-and-retention.md) supplies the
maintained qualified-image input collector and exact local image archive/load
controls. All 67 scoped tests and 13 readiness checks pass. Complete component/
version attribution, fresh-machine/off-host recovery and release remain open.

[Checkpoint90](90-locked-runtime-packaging.md) supplies maintained runtime
render/build commands, eight locked archives and the qualified source digest.
Final native/header parity, 65 scoped tests and 13 local readiness checks pass.
The inactive candidate retains all security/compiled-inventory/release gates.

[Checkpoint89](89-source-staging-verification.md) verifies the complete maintained
source recipe, staged version/core SQLite and fresh native/provenance checks.
All 13 local readiness checks pass after safe service restoration, without
migration/reset/seed. Locked runtime packaging and full release remain open.

[Checkpoint88](88-binpac-literal-bounds.md) records the source recipe's BinPAC
release/ASan/assertion-guard checks and full-build continuation. Existing pinned
preparation/build commands include the tracked patch/test; no extra dependency
or app migration/reset/reseed is introduced. Full runtime/release remains open.

[Checkpoint87](87-source-repository-metadata.md) documents current repository
metadata generation and configure evidence. The existing source-preparation/build
commands now include checked archive metadata. Full compilation/runtime/release
acceptance remains open; no app migration/reset/reseed is performed.

[Checkpoint86](86-linked-source-build.md) records current source-candidate commands
and linked CAF regression evidence. The exact complete source build and runtime/
release gates remain open. Local API/web readiness passes without changing data.

The isolated Zeek source-candidate commands and current limitations are in
[checkpoint85](85-maintained-zeek-source-build.md). They use the pinned compiler
and a fresh allowlisted source context, without changing the active app/runtime.
Complete linked build and release acceptance remain open.

Use [environment verification](29-environment-verification.md) for the maintained
installation, startup, test and dependency-audit commands. This repository has
implemented applications, migrations and synthetic fixtures. Exact tooling comes
from the committed manifests/lockfiles; do not recreate the workspace or replace
those files with an initial scaffold.

## Supported topology and pins

[ADR-0011](adr/ADR-0011-development-and-session-topology.md) keeps the active
repository at D:\personal\apps\mediguard. Native Windows is the exercised API/web
path; Docker Desktop's existing Linux engine hosts PostgreSQL and isolated tests.
WSL2 remains available for Linux-heavy sensor work. A separate Linux-home checkout
can help that work without moving the active repository or installing another
Docker daemon. Native fresh-machine Linux/macOS walkthroughs and remote CI remain
acceptance work; local Linux-container tests do not establish those claims.

| Component | Authoritative source |
|---|---|
| Node and pnpm | package.json, .nvmrc and pnpm-workspace.yaml |
| Python and uv | .python-version, pyproject.toml, uv.lock and verified runbook |
| Web dependencies | pnpm-lock.yaml and apps/web/package.json |
| Python dependencies | uv.lock and workspace package manifests |
| PostgreSQL image/ports/storage | infra/compose/compose.yaml and test.yaml |
| Zeek runtime/profile | infra/zeek/runtime.json and ADR-0020 |

Use the pinned frozen pnpm install and locked uv sync in the runbook. No global
runtime replacement, unpinned latest command or lockfile deletion is required.
Python checks use pytest/Ruff/mypy; client checks use Node's test runner and
browser checks use Playwright/Axe. Hugeicons remains the UI icon library.

## Configuration, startup and credentials

[scripts/bootstrap_env.py](../scripts/bootstrap_env.py) creates missing local
configuration with random secrets and preserves existing .env/.env.test files.
[.env.example](../.env.example) and [Settings](../apps/api/src/mediguard_api/settings.py)
contain actual supported names. Input limits and heartbeat/rule thresholds follow
the typed contracts and accepted ADRs, rather than the obsolete planning variables.

The web task uses the validated WEB_ORIGIN from .env as its port authority;
the fresh example defaults to http://127.0.0.1:3000. This checkout's verified
configured origin is recorded in [implementation state](implementation-state.md).
The API listens on http://127.0.0.1:8000. Run the API, continuous worker and web
tasks in three terminals using the runbook. The
finite worker command drains currently due work; worker-follow handles later
queued work/timers. make dev displays this same three-terminal instruction.

Migrations are explicit. Stop API/worker before upgrading an existing schema and
restart both afterwards. Startup never migrates, resets or seeds automatically.
The explicit idempotent synthetic seed preserves operator changes and privately
delivers unique admin/analyst/viewer credentials and the lab sensor token to
data/generated/local-demo/credentials.json. Read it privately; never publish it.
There is no shared default password or raw-token retrieval endpoint.

WEB_ORIGIN is an exact origin; API_ALLOWED_HOSTS is an explicit JSON host list.
SESSION_TTL_SECONDS controls absolute session lifetime. Loopback HTTP permits
local insecure cookies; deployed demo/production requires HTTPS, Secure/HttpOnly/
SameSite cookies and reviewed proxy attribution. Cookies/CSRF and sensor bearer
authority remain separate. External AI stays disabled until its existing review
and repository-supplied-credential gates pass. Never reuse global/other-repository
OpenAI credentials.

## Database and recovery safety

Developer PostgreSQL uses the persistent mediguard_dev database on loopback5432.
Tests require the separate mediguard_test database/user on loopback55432 and own
random migrated schemas. The disposable test service uses tmpfs; stopping it can
discard test data. Tests reject developer DB credentials. Never reset developer
volumes or seed production to recover from a setup error.

If Docker is stopped, start the same installed engine, inspect the existing
MediGuard container identities/image pins/health, and start only stopped required
containers. Preserve developer volumes, credentials and schema. Inspect actual
API/worker/web liveness before starting replacements. A missing engine or failed
readiness is not permission to delete data, recreate the project or install a
competing daemon. [Checkpoint70](70-api-worker-process-recovery.md) records an
actual safe service restoration without reset/recreation/seed.

```powershell
.venv/Scripts/python.exe scripts/doctor.py --services
```

## Synthetic sensor modes and release gates

The default implemented workflow forwards the closed reviewed hand-authored
metadata catalogue. It is fixture metadata, not observed device traffic. Source
registration, checkpoints, retries and replay preserve their original identities.
The pinned Zeek header-only verifier uses fixed constructed headers and strict
analyzer guards. Payload-sentinel authorization and the failed image-security gate
remain open; live/PCAP source registration and arbitrary capture inputs stay
disabled. Keep all intended replay/live features in the [roadmap](28-implementation-roadmap.md)
behind their original gates. Do not widen capture scope to troubleshoot missing
visibility. Any future approved capture still needs explicit interface/VLAN scope,
source/receive clocks, capture window, drop/visibility evidence and lab provenance.

## Verification and troubleshooting

Run the complete PostgreSQL functional gate, separate required capacity profile,
client/browser/accessibility checks, static checks and production build as
applicable. The runbook separates executed evidence from collection, skipped
checks and historical results. A same-machine clean install or local container
run is not fresh-machine, remote CI or production/release acceptance.

| Symptom | Safe first response |
|---|---|
| API live but not ready | Inspect PostgreSQL health, configured DB and migration head |
| UI shows queued data without results | Check worker-follow liveness and visible queue failures |
| No reviewed records | Check fixture identity, credential authority and durable checkpoint |
| Replay creates duplicates | Preserve state and investigate idempotency/transaction order |
| Timestamp order differs | Preserve source and receive times; inspect explicit time quality |
| Dependency drift | Restore the exact pins and frozen/locked installation |
| Restore needed | Follow the reviewed backup/restore runbook and preserve existing data |

Use [implementation state](implementation-state.md), [release requirements](17-deployment-and-release.md)
and the full roadmap for actual acceptance. Source/dependency/container scans,
backup/restore, independent review and retained P1/P2 commitments remain required.
