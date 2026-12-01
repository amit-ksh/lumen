# Devpost draft: Lumen

Draft text for the QNX Global Hackathon 2026 Devpost fields. Replace the repository and video placeholders before submitting. Every claim below is traceable to [../qnx-lab-evidence.md](../qnx-lab-evidence.md), [../qnx-lab.md](../qnx-lab.md), ADR-0065 or the README; keep it that way when editing. Deadline: 2026-12-15, 2:00 pm ET.

## Project name

Lumen

## Tagline (one line)

Agentless visibility for medical-device networks, demonstrated on a synthetic QNX 8.0 device.

## Inspiration

Medical devices cannot take monitoring agents: they are regulated, closed and validated as shipped. That leaves hospital security teams with stale asset lists and no evidence of what a device actually talks to. We wanted to show that useful, explainable visibility is possible from outside the device, using only network metadata, and to test the idea against a real-time OS of the kind these devices run on. QNX 8.0 gave us a realistic subject to observe.

## What it does

Lumen receives connection metadata from an authenticated sensor, maps addresses to registered devices, compares behaviour with a per-device approved baseline, and raises deterministic, versioned alerts with the original evidence attached. Analysts investigate with notes, assignment, status, a timeline and a printable report. Alerts keep severity, evidence confidence and identity confidence as separate fields, and a silent sensor is shown as a telemetry gap, never as proof of anything.

In the QNX lab, a synthetic bedside device runs on QNX 8.0 under QEMU. We switch it into scenario modes, a hypervisor tap observes its traffic, and Lumen raises real alerts: NET-002 (port outside the approved baseline) for `new-port` and NET-004 (recorded volume above the approved limit) for `burst`.

## How we built it

- **Lumen**: FastAPI and PostgreSQL (modular monolith, tenant-scoped queries, idempotent ingestion), a Python forwarder, a detection worker with deterministic rules, and a Next.js web app with a topology map, alert evidence, incident timeline and report, baselines, hash-chained audit log, MFA and OIDC lab, and retention tooling. A calm light interface, keyboard navigation, reduced-motion support and axe-core checks in the browser suite.
- **Sensor path**: Zeek (pinned container image, header-only profile) produces connection records.
- **QNX lab**: a C program built with the QNX SDP 8.0 `qcc` toolchain (GCC 12.2.0, x86_64 and aarch64), running on a QNX 8.0 QEMU guest.
- **Tap**: QEMU `filter-dump` outside the guest, rotated through the QEMU monitor, then a stdlib-only sanitizer that cuts every frame at the transport header and refuses a file unless zero payload bytes remain.

## How it uses QNX 8.0

The synthetic bedside device (`qnx/bedside-sim/bedside_sim.c`) uses native QNX Neutrino facilities deliberately:

- A **resource manager** (`dispatch`, `iofunc`, `resmgr_attach`) at `/dev/lumen-sim`: `cat` reads the device status, `echo burst > /dev/lumen-sim` changes its mode, unknown modes are rejected. Verified on a root-enabled lab guest.
- **Timer pulses on a channel** (`ChannelCreate`, `timer_create` with `SIGEV_PULSE`, `MsgReceivePulse`) drive a 10 Hz sampler (900 samples in a 90 s run).
- **`SCHED_RR` thread priorities** 30 (sampler), 20 (sender), 15 (resource manager), 10 (housekeeping), confirmed with `pidin`. We found that with `SIGEV_PULSE_PRIO_INHERIT` the sampler adopted the pulse's priority and ran at 10, and fixed it with an explicit pulse priority.
- Built with `qcc` for **x86_64 and aarch64**, warning-clean. The x86_64 binary ran on the guest.

Lumen itself runs no code on the QNX guest. The device is the monitored subject; the observation happens outside it.

## Challenges

- **Privilege**: on the stock guest image the unprivileged user cannot attach a resource manager at any path (`Operation not permitted`), and root login is disabled. We recorded that negative result, kept a documented FIFO fallback, and then built a separate root-enabled lab image to verify the resource manager honestly.
- **Header-only capture**: QEMU cannot rotate `filter-dump` itself, so the script deletes and recreates the filter through the monitor socket. The sanitizer had to learn IPv6 hop-by-hop headers after refusing the first real dump, and it refuses the whole file on any frame it cannot validate.
- **Metadata that looks like payload**: Zeek's byte counters come from IP and UDP length fields, so they are non-zero even though no payload was captured. We had to decide, and record in ADR-0065, how Lumen treats those header-derived sizes.
- **Staying honest**: the product's rules forbid claims about compromise, clinical effect or device internals, so every screen, caption and doc says what is and is not known.

## Accomplishments we are proud of

- A full path from a QNX 8.0 device mode switch to an explainable alert with original evidence, recorded end to end with zero payload bytes at every stage.
- Real findings, not just successes: the privilege result, the pulse priority inheritance behaviour, the IPv6 sanitizer case and the clock skew are all written down with the raw output.
- A one-command Docker demo, and a UI with separate severity, evidence and identity fields, a topology map, an append-only investigation history and a printable report.

## What we learned

- QNX's message-passing and resource-manager model makes a very natural "device with a file-like control surface": a few dozen lines turned status and scenario control into `cat` and `echo`.
- Explicit priorities matter: pulse priority inheritance can silently demote a time-critical thread, and `pidin` is the authority, not the program's own status line.
- Visibility without payloads is useful for investigation, but it is also limited; being explicit about those limits is part of the design.

## What's next

- Run the simulator on QNX hardware or an aarch64 guest (the aarch64 binary is built but never run).
- A second lab address so NET-001 (new peer) can be shown from the QNX guest, and DNS observation through an approved, reviewed path (DNS-001 cannot fire from tap data today).
- Investigate the QEMU dump timestamp skew (28 to 36 minutes ahead in recorded runs).
- A real SPAN/mirror lab with synthetic devices; production use is out of scope and would need independent review.

## Built with

QNX Neutrino RTOS 8.0, QNX SDP 8.0 (`qcc`, GCC 12.2.0), C, QEMU/KVM, Zeek, Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, Next.js, React, TypeScript, Docker, Playwright, axe-core.

## Links

- Repository (Apache-2.0): https://github.com/amit-ksh/lumen
- Demo video (YouTube, public, under 3 minutes): <fill in URL>
- Run it: `docker compose -f infra/compose/demo.yaml up --build`, then http://127.0.0.1:3020

## Category recommendation

**Robotics & Medical** is the right primary category: the subject is medical-device networks and the artefact is a monitoring and investigation tool built around a QNX 8.0 device. It also fits **Best use of QNX-specific technologies** if that prize or track exists in the final rules (we could not verify the exact prize list from the press material). The honest case: a resource manager, timer pulses on a channel and explicit `SCHED_RR` priorities are all used and verified on a running QNX 8.0 guest. The honest counter-case: the QNX code is a small synthetic device, and Lumen's own code does not run on QNX, so a judge weighting depth of QNX integration may rank it below projects that run their core logic on the RTOS. Check the final category wording on Devpost before choosing.

## Required disclosures

Synthetic lab data only. Not a medical device, not clinically validated, not certified. Alerts are investigative signals, not confirmed compromise. QNX SDP 8.0 used under the QNX Everywhere non-commercial licence; not affiliated with or endorsed by QNX or BlackBerry.
