# Run Lumen with Docker (synthetic lab demo)

One command starts the whole demo: database, migrations, seed data, API, detection worker, a sensor heartbeat and the web app. Everything is synthetic lab data. Nothing captures traffic, nothing installs on a device, and external AI is off.

## Prerequisites

- Docker Engine with the Compose plugin (Linux), Docker Desktop (macOS or Windows), 4 GB of free memory and about 3 GB of disk.
- Free ports `3020` and `8020` on `127.0.0.1`. The database is not published.

## Start

```
docker compose -f infra/compose/demo.yaml up --build
```

Add `-d --wait` to run in the background and return when everything is healthy. The first build takes about 3 minutes (about 2 on a fast link); later starts take about a minute, most of it the seed job checking that nothing is missing.

Open **http://127.0.0.1:3020**, choose **Sign in**, and use workspace `synthetic-lab`.

## Sign-in values

Lab-only passwords are generated at first start and kept in a Docker volume, never in an image or the repository, and never printed to the logs. Show them on request:

```
docker compose -f infra/compose/demo.yaml exec api python -m lumen_api.demo.credentials
```

Users: `admin`, `analyst` (good for a first look) and `viewer`.

## Reset and stop

- Stop, keep data: `docker compose -f infra/compose/demo.yaml down`. Starting again keeps everything; the seed step is idempotent.
- Clean reset (deletes the demo database, secrets and credentials): `docker compose -f infra/compose/demo.yaml down -v`.

## What the demo contains

A fictional "Lumen Synthetic Lab" workspace built from reviewed fixtures: four registered devices, one capture segment, one sensor, network metadata events, alerts from the deterministic rules (new peer, repeated failures, DNS outside the approved suffix, identity conflicts), pending inventory suggestions, an investigation with notes, and a second tenant that sees none of the first tenant's records. Alerts are investigative signals for a person to review, not findings. The QNX lab, Zeek replay and the audit-anchor store are not part of this stack.

A heartbeat service sends one sensor heartbeat a minute so the Overview shows recent contact. To see the telemetry-gap story (silence is a gap in visibility, not proof of anything), stop it for more than three minutes: `docker compose -f infra/compose/demo.yaml stop heartbeat`, then `start heartbeat` to recover.

## Seed the full developer demo

Use a fresh local dev database with the QNX lab tap and the WORM audit store running. Set `AUDIT_ANCHOR_BUCKET` in the ignored `.env` to a fresh bucket name for this database. If reusing a checkout, archive its prior `data/generated/` directory to keep credentials and forwarder checkpoints tied to the old database. [QNX lab setup](qnx-lab.md), [WORM audit store setup](adr/ADR-0055-worm-audit-anchoring-lab.md)

Start and migrate the local dev database from the repository root.

```powershell
python scripts/mg.py infra-up
python scripts/mg.py db-migrate
python scripts/mg.py seed-demo
```

Run `python scripts/mg.py api` in a separate terminal and wait for it to be ready. Then seed the fixtures, generate the QNX burst, and allow the lab sensors' heartbeat timers to elapse before draining the worker.

```powershell
python scripts/mg.py seed-demo-scenario --without-sensor-gap
python scripts/mg.py seed-qnx-lab
python scripts/mg.py qnx-demo --mode burst --window 30
Start-Sleep -Seconds 185
python scripts/mg.py worker
python scripts/mg.py audit-anchor --init-bucket --tenant-slug synthetic-lab
python scripts/mg.py audit-verify-anchor --tenant-slug synthetic-lab
```

Alerts should show NET-001, NET-002, NET-003, NET-004, DNS-001, ID-001, ID-002 and SYS-001. SYS-001 records the elapsed sensor heartbeat gap. NET-004 uses a new QNX burst after `seed-qnx-lab` publishes the connection limit. `audit-verify-anchor` should report `status=ok` and `database_checked=True` for `synthetic-lab`.

The three seed commands can be repeated against the same database without duplicating events or alerts. Run the QNX burst step once per clean demo to populate NET-004. Each subsequent burst captures a new window. Start `seed-demo-scenario --keepalive` after the gap has appeared if you want recent sensor contact while recording.

If the seed reports `anchor_object_conflict`, choose a fresh `AUDIT_ANCHOR_BUCKET` in the ignored `.env`, then rerun `audit-anchor --init-bucket` for `synthetic-lab` and verify it. Keep the older locked objects and bucket intact. Restart the local API with the new settings if you plan to open the Audit page.

## Troubleshooting

- **Port already in use**: set `LUMEN_DEMO_WEB_PORT` or `LUMEN_DEMO_API_PORT` in your local environment and rerun Compose. The web port override also sets the allowed web origin and public site URL.
- **See what is happening**: `docker compose -f infra/compose/demo.yaml ps -a` and `... logs seed` (the seed prints status lines, never credentials).
- **Seed said `incomplete`**: re-run `docker compose -f infra/compose/demo.yaml run --rm seed`; it only adds what is missing.
- **Sign-in fails after you deleted only one volume**: the secrets, database and credentials belong together. Run `down -v` and start again.
- **Windows**: use Docker Desktop with the WSL 2 backend and run the command from PowerShell or Git Bash in the repository folder.

## How it is built

On Docker Desktop for Linux amd64, the standalone web image is **407 MB**, down from **1.35 GB**. The pinned Node base accounts for about 335 MB of that size. The runtime adds only the traced Next.js server and its static and public assets.

Images use pinned base digests, multi-stage builds, locked dependencies (`uv sync --locked`, `pnpm install --frozen-lockfile`) and a non-root user. The lab guards of the seed commands still apply: development mode, demo mode, AI off, database `lumen_dev` with role `lumen`. The only addition is that the database host may be the private Compose name `db` (port 5432) when the image sets `LUMEN_LAB_CONTAINER=lumen-demo`; any other host, name, port or option is still refused.
