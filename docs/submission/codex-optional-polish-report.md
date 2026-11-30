# Optional polish verification report

2026-11-30, `codex/lumen-polish`, worktree `.claude/worktrees/codex-polish`. The three item commits are local to this branch.

| Item | Status | Commit | Result |
|---|---|---|---|
| 1. Demo web image | Partial | `05ba7a8` | 1.35 GB to 407 MB. Browser and proxy checks passed. The required pinned base alone exceeds the 300 MB target. |
| 2. QNX tap clock | Done | `59f8d86` | Two fresh 30-second burst runs reported three `normal` events each and raised NET-004. |
| 3. Developer demo seed | Done | `42a0ab6` | Fresh database showed all eight rule families and a verified WORM anchor chain. The repeat retained the same event and alert counts. |

Read `AGENTS.md`, the brief, the documentation index, implementation state, roadmap, environment and lab guides, and the relevant ADRs. Inspected the manifests and locks, migrations through `0057_qnx_lab_tap`, Compose services, Next.js config, QNX launcher and tap scripts, baseline and audit anchoring code, and the targeted tests. The plan was to verify the smaller runtime, measure the lab clock before correction, then verify the complete seed and its repeat. [Polish brief](codex-optional-polish.md), [local topology](../adr/ADR-0011-development-and-session-topology.md), [frozen identifiers](../adr/ADR-0064-product-rename-lumen.md), [QNX lab boundary](../adr/ADR-0065-qnx-synthetic-device-lab.md)

## 1. Demo web image

Changed `apps/web/next.config.ts`, `infra/docker/web.Dockerfile`, `infra/compose/demo.yaml` and `docs/run-with-docker.md`. Next.js traces the workspace and emits `apps/web/server.js` in the standalone tree. The runtime adds that tree, static files and public assets to the pinned base and runs as `65532:65532`. Compose derives image tags from the project and uses the selected web port for the public site URL and API web origin. The public build label and server-side rewrites worked in the built image. [Docker guide](../run-with-docker.md#how-it-is-built), [Next.js standalone output](https://nextjs.org/docs/app/api-reference/config/next-config-js/output)

| Command or check | Observed result |
|---|---|
| `docker image ls --format '{{.Repository}}:{{.Tag}} {{.Size}}'` | `lumen-demo-web:local 1.35GB` before, `lumen-demo-codex-web:local 407MB` after |
| `docker image inspect lumen-demo-web:local --format '{{.Id}} {{.Size}}'` | 1,346,875,894 bytes |
| `docker image inspect node:24.22.2-trixie-slim --format '{{.Size}} {{.Architecture}}'` | `334775600 amd64` |
| `docker image inspect lumen-demo-codex-web:local --format '{{.Size}} {{.Config.User}}'` | `406517132 65532:65532` |
| `docker compose --env-file .env -p lumen-demo-codex -f infra/compose/demo.yaml config --images` | Separate `lumen-demo-codex-api:local` and `lumen-demo-codex-web:local` tags |
| `docker compose --env-file .env -p lumen-demo-codex -f infra/compose/demo.yaml up --build -d --wait` | API, web, worker, database and heartbeat healthy. Init, migration and seed exited successfully. Published web 3022 and API 8022. |
| `volta run --node 24.22.2 node data/generated/standalone-smoke.mjs` | Chromium landing HTTP 200, sign-in HTTP 200, populated Overview, four Devices rows backed by the API, `/health/live` and `/health/ready` HTTP 200. Landing axe violations `none`. The browser check read the lab password in-process. |
| `volta run --node 24.22.2 --pnpm 10.33.4 pnpm install --frozen-lockfile` | Success with 456 packages and the existing lockfile |
| `volta run --node 24.22.2 --pnpm 10.33.4 pnpm prototype:sync` and `volta run --node 24.22.2 --pnpm 10.33.4 pnpm --filter '@lumen/web' build` | Local assets synced. Next.js 16.4.5 compiled and generated all static routes. |
| `volta run --node 24.22.2 --pnpm 10.33.4 pnpm --filter '@lumen/web' dev --port 3012` with `LUMEN_API_PORT=8012` | Ready. `/`, `/health/live` and `/health/ready` each returned HTTP 200. |

The pinned base sets a 334.8 MB floor in this Docker engine. The traced server and assets add 71.7 MB. Initial browser harness attempts stopped on a sign-in selector and axe context setup, then the corrected smoke completed. An attempt to launch `mg.py web` with the system Python returned `local_web_configuration_invalid`. The direct pinned pnpm dev command passed.

## 2. QNX tap clock

Changed `scripts/qnx_demo.py`, `scripts/qnx_tap_sanitize.py`, `scripts/qnx_tap_import.py`, the two corresponding unit test files, `README.md`, `docs/qnx-lab.md` and `docs/qnx-lab-evidence.md`. The root cause was filter-dump adding virtual uptime to an RTC-derived epoch at each filter creation. Windows and WSL agreed to the second and the QNX guest was about four seconds behind. A 14-byte Ethernet-header probe observed the first packet around 4 hours 55 minutes ahead of host UTC. The running QEMU had no explicit `-rtc` flag. The runner now measures a per-window offset and passes it explicitly to `--clock-offset-seconds`. The importer keeps the measurement and original first and last packet timestamps in `import.json`. [Verbatim measurements and burst output](../qnx-lab-evidence.md#update-2026-11-30-rotated-tap-clock), [QEMU 10.2.1 filter-dump source](https://raw.githubusercontent.com/qemu/qemu/v10.2.1/net/dump.c)

| Command or check | Observed result |
|---|---|
| `[DateTimeOffset]::UtcNow`, `wsl -d Ubuntu -- date -u`, and `guest('date -u')` using `scripts.qnx_demo` | Windows PowerShell lacked `Get-Date -AsUTC`. The substitute host reading and paired clocks are in the evidence. |
| `wsl -d Ubuntu -- qemu-system-x86_64 --version` | `10.2.1 (Debian 1:10.2.1+ds-1ubuntu3.3)` |
| `wsl -d Ubuntu -- bash data/generated/clock-probe.sh` | Isolated HMP filter with a 14-byte capture limit. Initial WSL invocation timed out. Subsequent valid probe opened at 11:31:25Z and read first packet at 16:26:28Z. |
| `cmd /d /c qnx\bedside-sim\build.bat` | x86_64 and aarch64le built. The lab run used the x86_64 executable. |
| `python scripts/mg.py qnx-demo --mode burst --window 30` | Offset `-17559`, 2,822 sanitized packets, zero payload bytes, three Zeek connections, API `{'normal': 3}`, NET-004 medium with one match. The fresh developer seed independently repeated it with offset `-18537`, 2,874 packets, zero payload bytes and the same detection result. |
| `.venv/Scripts/python.exe -m pytest -q tests/test_qnx_tap_sanitize.py tests/test_qnx_tap_import.py` | 18 passed |
| `.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_qnx_lab_tap.py` | 27 passed |

The correction uses a whole-second offset estimated from the measured window and retains the original timestamp evidence. The result applies to the synthetic QEMU tap setup. The pre-existing QNX VM stayed running. The simulator launched for verification was stopped, and `pidin` listed no simulator threads afterward.

## 3. Developer demo seed

Changed `scripts/demo_scenario.py`, `scripts/mg.py`, `tests/test_demo_scenario.py`, `README.md`, `docs/run-with-docker.md`, `docs/demo-video-script.md` and `docs/submission/video-script.md`. The seed reports a WORM object conflict as a refusal with the fresh-bucket recovery setting and exit status 2. The documented path uses the existing `seed-qnx-lab` baseline and a new burst observed after publication. It allows the sensor timers to elapse before evaluating SYS-001. The baseline publication and write-once checks are exercised through the existing APIs. [Full developer demo sequence](../run-with-docker.md#seed-the-full-developer-demo), [volume rule ADR-0046](../adr/ADR-0046-approved-connection-volume.md), [WORM anchor ADR-0055 and MG-088](../adr/ADR-0055-worm-audit-anchoring-lab.md)

The initial isolated run of `python scripts/mg.py db-migrate`, `python scripts/mg.py seed-demo`, and `python scripts/mg.py seed-demo-scenario` produced 15 retained events and six alert families (NET-001 through NET-003, DNS-001, ID-001, ID-002). Its output ended with `incomplete: no alert yet for SYS-001` and `skipped audit anchor: anchor command exit 1`. The direct `audit-anchor` command reported `anchor_signing_key_invalid`. After regenerating the private lab signing seed in the required base64 format, `audit-anchor --init-bucket --tenant-slug synthetic-lab` stored the first object and `audit-verify-anchor --tenant-slug synthetic-lab` returned `status=ok anchors=1 latest_sequence=100 database_checked=True`. The first live burst added NET-004. The two SYS-001 records observed after that baseline repeat belonged to the fixture and QNX tap sensors respectively.

The final clean run used a new named dev volume in the same `mgcodex` project, a fresh WORM bucket and archived local seed state. The earlier database and locked objects were retained.

| Command or check | Observed result |
|---|---|
| `docker compose --env-file .env -p mgcodex -f infra/compose/compose.yaml -f data/generated/fresh-db.override.yaml up -d --wait db` | Fresh PostgreSQL volume healthy on 56444 |
| `python scripts/mg.py db-migrate` | Alembic head `0057_qnx_lab_tap` |
| `python scripts/mg.py seed-demo`; `python scripts/mg.py api` | `seed_status: created`. API on 8012 returned readiness HTTP 200. |
| `python scripts/mg.py seed-demo-scenario --without-sensor-gap` | 15 new network events, seven accepted DNS records, four accepted identity records, one pending suggestion, DNS investigation, second tenant saw zero first-tenant records, first audit anchor created |
| `python scripts/mg.py seed-qnx-lab`; `python scripts/mg.py qnx-demo --mode burst --window 30` | Lab baseline and tap metadata verified. 3 new events, NET-004 medium, time quality `{'normal': 3}`. |
| `Start-Sleep -Seconds 185`; `python scripts/mg.py worker` | `actions: 2`, `failed: 0`, `scheduled_timers: 0` |
| `python scripts/mg.py audit-anchor --init-bucket --tenant-slug synthetic-lab`; `python scripts/mg.py audit-verify-anchor --tenant-slug synthetic-lab` | `status=anchored anchor_index=2 sequence=102`, then `status=ok anchors=2 latest_sequence=102 database_checked=True` |
| Authenticated `/api/v1/alerts`, `/api/v1/audit/anchors` and `/api/v1/dashboard/summary` readback | 18 retained events. One each for NET-001 through NET-004, DNS-001, ID-001 and ID-002. Two SYS-001 records associated with separate sensors. |
| Repeat `seed-demo`, `seed-qnx-lab`, and `seed-demo-scenario --without-sensor-gap` | Both base seeds `already_applied`. Zero new network events, seven duplicate DNS records, four duplicate identity records. API readback stayed at 18 events with the same nine alerts in the same eight families. |
| `python scripts/mg.py audit-verify-anchor --tenant-slug synthetic-lab` after the repeat | `status=ok anchors=3 latest_sequence=106 database_checked=True`. The seed logins and heartbeat advanced the audit chain. |
| `.venv/Scripts/python.exe -m pytest -q tests/test_demo_scenario.py tests/test_demo_scenario_rules.py` | 18 passed |
| `.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_demo_seed.py tests/integration/test_demo_scenario.py tests/integration/test_audit_anchors.py` | 43 passed, 1 skipped. The optional `test_minio_object_lock` requires its separate `LUMEN_TEST_MINIO_ENDPOINT` setup. The developer sequence verified actual writes and checks against the isolated MinIO store. |

## Isolation and checks

- Generated ignored `.env` and `.env.test` with `python scripts/bootstrap_env.py` and `python scripts/bootstrap_env.py --test`, using the specified ports and `LUMEN_COMPOSE_PROJECT=mgcodex`. Used an isolated MinIO endpoint on 19012 with an ignored Compose override for a persistent WORM volume. Installed uv 0.13.7 locally and synced the locked Python packages with Python 3.13.18.
- `volta run --node 24.22.2 --pnpm 10.33.4 python scripts/mg.py lint` passed for all three items. Ruff reported 589 files already formatted, mypy checked 301 source files, and web lint and type generation passed. `git diff --check` passed. The full pytest suite was skipped per the memory limit. The full-tree secret scanner was stopped after a prolonged silent run. Its same `detect_secrets` filters scanned all 17 changed implementation and documentation paths with zero findings.
- Stopped the isolated demo with `docker compose --env-file .env -p lumen-demo-codex -f infra/compose/demo.yaml stop`. Stopped `db` and `lab-worm` in `mgcodex` and `db-test` in `mgcodex-test`. `docker compose ls` afterward showed only the pre-existing `mgclaude`, `mgclaude-test`, `mgtap` and `mgtap-test` projects. The named database and WORM volumes were retained. Stopped the native web and API sessions.

The remaining optional target is the web image size under 300 MB. The verified local anchor uses lab custody. MG-088 tracks independent and managed anchoring beyond this scope. The three item commits, this local report, and the linked lab evidence are the handoff.
