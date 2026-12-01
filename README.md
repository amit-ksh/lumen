# Lumen

**Agentless visibility for medical-device networks: passive network metadata, deterministic rules, evidence for a human to review. Nothing is installed on the device.**

[![Licence: Apache-2.0](https://img.shields.io/badge/licence-Apache--2.0-blue.svg)](LICENSE)

Built for the QNX Global Hackathon 2026 (category: Robotics & Medical). Lumen was formerly named MediGuard (see [ADR-0064](docs/adr/ADR-0064-product-rename-lumen.md)).

![Lumen landing page](docs/images/landing.png)

> **Synthetic lab data only.** Lumen is not a medical device, is not certified, makes no clinical claims and takes no control actions. Alerts are investigative signals for a person to review, not confirmed compromise. See [Boundaries and limitations](#boundaries-and-limitations).

## Why

Medical-device networks have blind spots. Many devices cannot take a monitoring agent: they are regulated, closed and validated as shipped, so changing the image is not an option. Security teams are left with asset lists that go stale and no evidence of what a device actually talks to.

Lumen takes the other route. It watches connection **metadata** from a mirror or tap, compares it with what each registered device is approved to do, and gives an analyst the original evidence behind every signal. It never looks inside the device and never inspects packet payloads.

## What it does

- Receives connection metadata (Zeek `conn.log` style records) from an authenticated sensor, idempotently: retries and replays never create duplicates.
- Maps addresses to registered devices with static, segment-scoped identity, and keeps **severity, evidence confidence and identity confidence** as three separate fields.
- Applies versioned, deterministic, explainable rules (new peer, new port or transport, volume over an approved limit, failures, DNS outside the approved suffix, identity conflicts) against per-device baselines.
- Shows the original evidence, with source event time and server receive time kept apart.
- Lets people investigate: notes, assignment, status, a timeline and a printable report, all in an append-only history.
- Treats silence as a **telemetry gap**, never as proof that anything is fine or wrong.

## How Lumen uses QNX 8.0

The QNX work is a lab in which a synthetic QNX 8.0 bedside device is the *monitored subject*, so Lumen has something realistic to observe without an agent on any device. Everything below is recorded from real runs in [docs/qnx-lab-evidence.md](docs/qnx-lab-evidence.md) (guest `QNX lumen-qnx 8.0.0 ... x86pc x86_64`, QEMU/KVM in WSL2). Design record: [ADR-0065](docs/adr/ADR-0065-qnx-synthetic-device-lab.md). Operator guide: [docs/qnx-lab.md](docs/qnx-lab.md).

**1. A synthetic bedside device written in C for QNX Neutrino** ([`qnx/bedside-sim/bedside_sim.c`](qnx/bedside-sim/bedside_sim.c)). It is labelled synthetic in its output, sends only lab traffic, and uses native QNX facilities on purpose:

| QNX feature | Use in the simulator |
|---|---|
| Resource manager (`dispatch`, `iofunc`, `resmgr_attach`) | `/dev/lumen-sim`: `cat` reads the status, `echo burst > /dev/lumen-sim` switches the scenario mode, an unknown mode is rejected (`echo` exits 1). Verified on a root-enabled guest. |
| Timer pulses on a channel (`ChannelCreate`, `timer_create` with `SIGEV_PULSE`, `MsgReceivePulse`) | The 10 Hz sampler runs from pulses, not signals. 900 samples in 90 s were counted. |
| `SCHED_RR` thread priorities | sampler 30, sender 20, control/resmgr 15, housekeeping 10, confirmed by `pidin` (`30r`, `20r`, `15r`, `10r`). |

One finding from the lab: with `SIGEV_PULSE_PRIO_INHERIT` the sampler thread adopted the pulse's priority and ran at 10, so the committed source gives the pulse an explicit priority. The simulator builds warning-clean with `qcc` (GCC 12.2.0) for both x86_64 and aarch64 (`-Vgcc_ntox86_64`, `-Vgcc_ntoaarch64le`). Only the x86_64 build has been run.

**2. A passive tap outside the guest.** QEMU `filter-dump` copies the guest's packets at the hypervisor, the equivalent of a SPAN port on a virtual switch. A header-only sanitizer ([`scripts/qnx_tap_sanitize.py`](scripts/qnx_tap_sanitize.py)) cuts every frame at the end of its transport header and refuses the file unless **0 payload bytes** remain (all three recorded dumps: `payload_bytes` 0; a search for the simulator's marker string found 0 matches). A pinned Zeek container then produces connection records, and the forwarder sends them to Lumen. No byte of this runs on the device.

**3. Real alerts from that traffic**, recorded end to end (tap to API to UI):

| Mode set with `echo <mode> > /dev/lumen-sim` | What the tap saw | Lumen alert |
|---|---|---|
| `new-port` | 124 packets, 0 payload bytes; extra flow to udp/5999 | **NET-002** (port or transport outside approved baseline), medium, evidence confidence high, identity confidence high, responder `10.0.2.2:5999/udp` |
| `burst` | 2850 packets, 0 payload bytes; one udp/5683 flow | **NET-004** (recorded connection volume above the approved limit), medium, `orig_bytes` 69064 against the 32768 limit |

![Alerts page with the NET-002 and NET-004 alerts raised from QNX lab traffic](docs/images/qnx-alerts.png)

Honest limits of this evidence are listed under [Boundaries and limitations](#boundaries-and-limitations). Lumen does not claim to run on, or support, real QNX medical devices.

## Architecture

```mermaid
flowchart LR
  subgraph lab["Lab host (QEMU)"]
    dev["Synthetic QNX 8.0 device<br/>bedside-sim (C)<br/>/dev/lumen-sim, SCHED_RR"]
    tap["Hypervisor tap<br/>QEMU filter-dump"]
    dev -. "guest packets" .-> tap
  end
  tap --> san["Header-only sanitizer<br/>0 payload bytes or refuse"]
  san --> zeek["Pinned Zeek<br/>strict-metadata profile"]
  zeek --> fwd["Forwarder<br/>authenticated, idempotent"]
  fwd --> api["Lumen API (FastAPI)<br/>validate, store, tenant-scoped"]
  api --> db[("PostgreSQL")]
  db --> worker["Detection worker<br/>deterministic rules"]
  worker --> db
  api --> web["Lumen web (Next.js)<br/>evidence, investigations"]
```

The API is a modular monolith. Sensor identity and tenant come from the authenticated credential, never from the event body. See [docs/04-architecture.md](docs/04-architecture.md).

## Quick start (Docker, one command)

Needs Docker with Compose, about 4 GB of free memory, and free ports 3020 and 8020 on 127.0.0.1. Full guide: [docs/run-with-docker.md](docs/run-with-docker.md).

```
git clone https://github.com/amit-ksh/lumen.git
cd lumen
docker compose -f infra/compose/demo.yaml up --build
```

Open **http://127.0.0.1:3020**, choose **Sign in**, workspace `synthetic-lab`, user `analyst`. Lab-only passwords are generated at first start and never printed to the logs; show them with:

```
docker compose -f infra/compose/demo.yaml exec api python -m lumen_api.demo.credentials
```

Reset with `docker compose -f infra/compose/demo.yaml down -v`. The Docker demo does not include the QNX lab, Zeek replay or the audit-anchor store.

## QNX lab

Needs QNX SDP 8.0 (see [Acknowledgements](#acknowledgements)) and a QNX 8.0 QEMU image. The lab steps are in [docs/qnx-lab.md](docs/qnx-lab.md); the short version, on the Windows host with WSL driving the VM:

```
qnx\bedside-sim\build.bat                                   # qcc for x86_64 and aarch64
TAP=1 ~/qnx-vm/start-qnx.sh start                           # in WSL: boot the guest with the tap
python scripts/mg.py seed-qnx-lab                           # device, baseline and tap sensor in Lumen
qnx/scripts/deploy-and-run.sh --duration 600                # run the simulator on the guest (root-enabled lab image for /dev/lumen-sim)
python scripts/mg.py qnx-demo --mode burst --window 30      # modes: normal new-peer new-port burst unapproved-name
```

`qnx-demo` sets the mode over ssh, opens a fresh tap window, sanitizes, runs the Zeek import, forwards to Lumen, drains the worker and prints the events and alerts read back through the authenticated API. The lab credentials in the evidence are for a QEMU user-mode guest reachable only on `127.0.0.1`.

## Developer setup

The supported route is Windows/PowerShell with Docker Desktop (Linux engine); Linux and macOS are not part of the verified matrix. Pins: Node 24.22.2, pnpm 10.33.4, Python 3.13, uv 0.13.7, PostgreSQL 18 (digest-pinned). Details: [docs/05-environment-setup.md](docs/05-environment-setup.md).

```
pnpm install --frozen-lockfile
python -m pip install --target .tools/uv uv==0.13.7
.tools/uv/bin/uv.exe sync --locked --all-packages
python scripts/bootstrap_env.py          # writes the ignored .env with generated lab secrets
python scripts/mg.py infra-up            # PostgreSQL in Docker
python scripts/mg.py db-migrate
python scripts/mg.py seed-demo
python scripts/mg.py api                 # separate terminals: api, worker-follow, web
python scripts/mg.py worker-follow
python scripts/mg.py web
```

Generated lab credentials live in `data/generated/local-demo/credentials.json` (ignored by Git). Keep `AI_ENABLED=false`. Checks: `pnpm typecheck`, `pnpm lint`, `pnpm build`, `python scripts/mg.py test` (backend), `python scripts/mg.py test-app` (browser, includes axe accessibility checks). The [end-to-end testing guide](docs/e2e-testing-guide.md) walks through the running demo.

With the API running, use the developer demo seed sequence to populate alerts, the DNS investigation and the audit anchor. [Full developer demo seed](docs/run-with-docker.md#seed-the-full-developer-demo)

## Features

| Feature | Where to look |
|---|---|
| Overview with sensor contact, visibility gaps and live refresh | ![Overview](docs/images/overview.png) |
| Topology map of sensors, capture segments and devices, with a keyboard list view and an explicit "telemetry gap" node style | ![Topology](docs/images/topology.png) |
| Alerts with original evidence: rule id and version, specification digest, source time versus receive time, three separate confidence fields | ![Alert evidence](docs/images/alert-evidence.png) |
| Incident timeline and print-ready incident report (notes and status changes are append-only) | ![Incident report](docs/images/incident-report.png) |

Also in the app:

- **Baselines**: immutable, scoped, versioned approved peers, ports and volume limits ([ADR-0016](docs/adr/ADR-0016-immutable-scoped-baseline-publication.md), [ADR-0046](docs/adr/ADR-0046-approved-connection-volume.md)).
- **Audit chain**: hash-chained local audit log with a bounded verify; signed anchors to a local write-once lab bucket ([ADR-0034](docs/adr/ADR-0034-bounded-local-audit-verification.md), [ADR-0055](docs/adr/ADR-0055-worm-audit-anchoring-lab.md)). The lab bucket is not independent custody.
- **MFA and OIDC lab**: TOTP second factor and a local OIDC provider lab ([ADR-0052](docs/adr/ADR-0052-local-mfa-and-oidc-lab.md)).
- **Retention**: approved, audited, bounded purge of source evidence with recovery records (see `docs/115-*` onward and the roadmap).
- **Inventory and imports**: devices, capture segments, sensors, and synthetic CMMS/NAC/LLDP import previews that only ever create suggestions ([ADR-0057](docs/adr/ADR-0057-synthetic-external-imports.md)).
- **Optional external AI drafts**: present but **disabled**; see below.
- **A calm, light interface** (Inter, one accent colour), keyboard navigation, reduced-motion support, and axe-core accessibility checks in the browser suite. Sign-in opens as a dialog from the landing page.

## Boundaries and limitations

Read these before judging anything above.

- **Synthetic lab data only.** No real patient traffic, PHI or customer captures. All devices, addresses and names are fictional.
- **Not a medical device, not certified.** No clinical interpretation, regulatory or compliance claim, and no advice to disconnect, disable or replace any device. Lumen has no control actions at all: no blocking, isolation or reboot.
- **No payloads.** Packet payloads are never inspected, stored or forwarded. Network metadata can still be sensitive in real settings.
- **No device internals.** Lumen sees connection metadata only: no process names, PIDs, files, syscalls or firmware.
- **Alerts are investigative signals, not confirmed compromise.** A silent sensor is a telemetry gap, not proof of either.
- **QNX evidence is narrow.** A synthetic simulator under QEMU on one x86_64 guest. Lumen runs no code on the device and has not been tested on QNX hardware or real devices.
- **DNS-001 cannot fire from tap data.** DNS query names are payload, the header-only Zeek profile has no DNS analyzer and the tap path imports `conn.log` only. DNS-001 is demonstrated from reviewed synthetic fixtures instead. NET-003 does not fire from the tap either (the 30 s heartbeat gives about two rejected connections, the rule needs five in 60 s).
- **NET-001 needs a second lab address.** QEMU user-mode networking offers only one peer address, so `new-peer` varies the port on the same host. A genuinely new IP peer from the QNX guest is not demonstrated (NET-001 is demonstrated in the seeded scenario).
- **Tap timestamps.** `qnx-demo` measures a correction against host UTC for each rotated window and records it with the original packet times. The verified burst import reported `time_quality: normal` and raised NET-004. [QNX lab evidence](docs/qnx-lab-evidence.md#update-2026-11-30-rotated-tap-clock)
- **The aarch64 build was never run.** It compiles warning-clean; there was no aarch64 guest.
- **`resmgr=` status field is unreliable.** `pidin` is authoritative for priorities (documented in the evidence).
- **External AI is disabled.** No OpenAI or other external call is made, no key is required, and AI cannot detect, change severity or close anything.
- **Not production software.** Local lab only; no SLA, no commercial multi-tenant claim, no independent audit custody.

## Repository layout

```
apps/api/        FastAPI service, detection worker, demo seed
apps/forwarder/  authenticated, idempotent metadata forwarder (and QNX tap mode)
apps/web/        Next.js web app (landing, workspace, report)
packages/        shared typed contracts and runtime helpers
qnx/             bedside-sim (C, QNX 8.0) and lab scripts
scripts/         mg.py task runner, tap sanitizer/importer, PCAP and Zeek tooling
infra/           Docker demo (compose), pinned Zeek, appliance and SIEM labs
docs/            product docs, ADRs (docs/adr), evidence; start at docs/README.md
tests/           pytest, browser (Playwright + axe) and client tests
```

Product intent: [PRODUCT.md](PRODUCT.md). Interface system: [DESIGN.md](DESIGN.md). Boundaries and engineering rules: [AGENTS.md](AGENTS.md).

## Licence

Apache License 2.0, see [LICENSE](LICENSE).

## Acknowledgements

- **QNX Software Development Platform 8.0**, used under the QNX Everywhere non-commercial licence, to build and run the synthetic device. QNX and Neutrino are trademarks of BlackBerry Limited; this project is not affiliated with or endorsed by QNX.
- **[Zeek](https://zeek.org/)** for passive connection metadata (pinned container image, header-only profile).
- PostgreSQL, FastAPI, Next.js, Playwright and axe-core, Hugeicons (free set).
