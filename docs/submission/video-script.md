# Lumen demo video script (target 2:40, hard limit 3:00)

For the QNX Global Hackathon 2026 (Robotics & Medical). Public on YouTube, under 3 minutes. Everything on screen is synthetic lab data. The longer product walkthrough is [../demo-video-script.md](../demo-video-script.md); its Honest-claims rules apply here with one deliberate change, below.

## Honest-claims rules (apply to voice-over, captions, title, description)

Say:

- "Agentless monitoring of network **metadata**. No agent on the device."
- "A **synthetic** QNX 8.0 device in a lab, running under QEMU. Lumen runs no code on it."
- "Alerts are **investigative signals** for a human to review."
- "Severity, evidence confidence and identity confidence are separate."
- "Synthetic lab data."

Change from the older script: the old rule forbids any mention of QNX. For this submission you **may** say that the lab device runs on QNX 8.0 and that Lumen observed its traffic. You still must not say that Lumen runs on QNX, supports real QNX medical devices, or has been tested on QNX hardware or real devices. It has not.

Never say or show: "detects attacks/compromise", "stops", "blocks", "protects patients", "secure", "clinical", "patient safety", "FDA", "HIPAA", "certified", "compliant"; anything inside a device (processes, files, firmware); advice to disconnect, disable, isolate or replace a device; "AI" as a detector (AI is off); production readiness; passwords, tokens or the credentials file on screen.

## Timeline

| Scene | Time | Length |
|---|---|---|
| 1 Hook | 0:00 to 0:10 | 10 s |
| 2 The problem | 0:10 to 0:28 | 18 s |
| 3 QNX 8.0 device | 0:28 to 1:00 | 32 s |
| 4 Drive the device and run the demo | 1:00 to 1:25 | 25 s |
| 5 Alert with evidence | 1:25 to 2:00 | 35 s |
| 6 Topology and incident report | 2:00 to 2:22 | 22 s |
| 7 Boundaries | 2:22 to 2:34 | 12 s |
| 8 Close | 2:34 to 2:40 | 6 s |

Before recording, follow the [developer demo seed sequence](../run-with-docker.md#seed-the-full-developer-demo) to populate the DNS investigation, verify the audit anchor and confirm the alert families. In scene 4 you can capture a new burst to show the live pipeline. Use the values from the resulting alert when you record the voice-over.

## Scenes

### 1. Hook (0:00 to 0:10)

Screen: landing page at `http://127.0.0.1:3010/` (or 3020 on the Docker demo), hero visible. Slow scroll down to the new "Built alongside QNX 8.0" section.

Caption: "Lumen. Agentless visibility for medical-device networks."

Voice-over: "Hospitals run devices they cannot put agents on. Lumen watches their network metadata instead, and hands a human the evidence."

### 2. The problem (0:10 to 0:28)

Screen: stay on the QNX section (four cards: device, tap, sanitizer, Zeek then Lumen), then scroll to the boundaries cards ("No agent, no image changes", "Metadata only").

Caption: "Regulated devices cannot take an agent. Lumen installs nothing."

Voice-over: "Medical devices are regulated and validated as shipped, so you cannot add monitoring software. Lumen sits outside the device: a tap, a sanitizer that keeps headers only, Zeek for connection metadata, and deterministic rules. No packet payloads, nothing inside the device."

### 3. The QNX 8.0 device (0:28 to 1:00)

Screen: a terminal ssh'd into the QNX guest (`ssh root@127.0.0.1 -p 2222`, lab credentials entered off camera or pre-authenticated). Font large (at least 18 pt). Run, with a short pause after each:

```
uname -a
pidin -p bedside-sim
cat /dev/lumen-sim
```

Point out in `pidin`: priorities `30r`, `20r`, `15r`, `10r` (r means SCHED_RR). In the `cat` output: `synthetic=1`, `mode=normal`.

Caption 1 (at `uname`): "QNX 8.0 guest, QEMU, synthetic lab device."
Caption 2 (at `pidin`): "SCHED_RR priorities 30 / 20 / 15 / 10 (sampler, sender, resource manager, housekeeping)."
Caption 3 (at `cat`): "Resource manager at /dev/lumen-sim."

Voice-over: "This is QNX 8.0 under QEMU. The bedside device is a C program I wrote for QNX: a sampler driven by timer pulses at priority thirty, a sender at twenty, a resource manager at fifteen and housekeeping at ten, all real-time round-robin, and pidin confirms it. Reading the device node gives its status. It is synthetic and labelled that way. It is not a medical device."

### 4. Drive the device and run the demo (1:00 to 1:25)

Screen: same terminal.

```
echo burst > /dev/lumen-sim
cat /dev/lumen-sim
```

Then a second terminal in the repo root (Windows):

```
python scripts/mg.py qnx-demo --mode burst --window 30
```

Show the first lines of its output scrolling (mode set, window opened, sanitized with `payload_bytes` 0, Zeek import, forwarder complete). Cut or speed up the 30 second wait to about 6 seconds of video; say so with a caption.

Caption 1: "echo burst > /dev/lumen-sim: the device sends about 50x telemetry."
Caption 2: "Tap, sanitize (0 payload bytes), Zeek, forward. Wait shortened."

Voice-over: "Writing to the device node switches a scenario. Burst makes the device send about fifty times its normal telemetry. One command opens a tap window outside the guest, sanitizes it to headers only, runs Zeek and forwards the metadata to Lumen. The sanitizer reports zero payload bytes."

### 5. The alert appears, with evidence (1:25 to 2:00)

Screen: sign in as `analyst` (type the password off camera; never show it). Click path: **Alerts**, **Investigative alert records**; the NET-004 row (Medium severity, rule NET-004 v1) is at or near the top. Click **Review alert**. Scroll the evidence panel: the three chips, rule id and version, source event time versus server record time, the responder, the volume figures. If time allows, go back and open the NET-002 alert from the `new-port` run.

Caption 1: "NET-004: recorded volume above the approved limit."
Caption 2: "Severity, evidence confidence, identity confidence: three separate fields."
Caption 3: "An investigative signal, not a verdict."

Voice-over: "And here is the alert. The device's flow carried about sixty-nine thousand header-derived bytes against an approved limit of thirty-two thousand. Notice three separate properties: severity, evidence confidence, and identity confidence. The rule is deterministic and versioned, and the original evidence is here, with the source clock kept apart from the server's receive time. This is a signal for a person to investigate, not a verdict."

Number check before recording: read the actual figures on the evidence panel and say what is on screen (the recorded run had `orig_bytes` 69064 and a 32768 limit).

### 6. Topology and incident report (2:00 to 2:22)

Screen: click **Topology** (sensor, capture segment and devices, QNX bedside simulator among them if seeded), then **Incidents**, open **Demo: DNS name outside the approved suffix (synthetic)**, show the timeline, click **Export report** and pause on the report header banner.

Caption 1: "Topology: where the sensor looks. Coverage is unverified."
Caption 2: "Notes and status changes are append-only. Humans decide."

Voice-over: "The topology shows what the sensor watches, with telemetry gaps drawn as gaps, never as safe. Humans own the outcome: assignment, notes and status are an append-only timeline, and the report prints with a banner saying these are signals, not confirmed compromise."

### 7. Boundaries (2:22 to 2:34)

Screen: landing page, boundaries section, or the README "Boundaries and limitations" heading.

Caption: "Synthetic lab data. Not a medical device. No payloads. No device control."

Voice-over: "The limits: synthetic lab data only, no clinical claims, no payload inspection, no control actions. The QNX device is a simulator under QEMU; Lumen runs nothing on it and has not been tested on real devices."

### 8. Close (2:34 to 2:40)

Screen: README top or the landing hero with the repo URL as an end card.

Caption: "Lumen. Apache-2.0. github.com/amit-ksh/lumen"

Voice-over: "Lumen: visibility for the networks of devices we cannot touch."

## Pre-recording checklist

1. QNX VM: `TAP=1 ~/qnx-vm/start-qnx.sh start` in WSL; `~/qnx-vm/start-qnx.sh status` says running. Use the root-enabled lab image so `/dev/lumen-sim` attaches.
2. Simulator running on the guest: `SKIP_BUILD=1 QNX_USER=root QNX_PASS=lumenlab qnx/scripts/deploy-and-run.sh --duration 900` (credentials read off camera; do not show the command line with the password in the terminal you film, use an environment variable set beforehand).
3. Lumen: `mg.py infra-up`, `db-migrate`, `seed-demo`, `seed-demo-scenario`, **`seed-qnx-lab`**; API, `worker-follow` and web running; `doctor.py --services` says ready.
4. Rehearse `mg.py qnx-demo --mode burst --window 30` once off camera so the Zeek image is present (`docker pull` by digest if not) and so NET-004 already exists. Rehearse the `new-port` mode too. Duplicate runs do not create duplicate alerts (idempotent), but the forwarder checkpoint may need clearing after a DB reset.
5. Start `seed-demo-scenario --keepalive` in a spare terminal so the sensor does not open heartbeat-gap alerts while recording. Note that the QNX tap sensor sends one heartbeat per forwarder run, so a SYS-001 gap alert for it is expected and is a telemetry gap; narrate it as such if it shows.
6. Browser: Chrome or Edge, 1440x900, 100 percent zoom, private window, bookmarks hidden, notifications off, devtools closed. Use a production build (`pnpm build`, `pnpm --filter @lumen/web start`) so the Next.js dev badge is absent.
7. Motion: **reduced motion OFF** (Windows Settings, Accessibility, Visual effects, Animation effects ON).
8. Terminal: dark theme, 18 pt or larger, only the lab guest and repo shells open, no history with credentials, prompt without personal paths if possible.
9. Never show: `data/generated/`, `.env`, the credentials file, tokens or the audit-anchor secrets.
10. Rate limits: each role gets 120 reads a minute; do not rehearse and record in the same minute.
11. After recording, check the final cut for any on-screen password or token, then upload as **Public** on YouTube with the title "Lumen: agentless visibility for medical-device networks (QNX 8.0 lab)". Description: the one-line pitch, the repo link, and "Synthetic lab data. Not a medical device. Investigative signals, not findings."
12. Total length must be under 3:00 after editing; the target is 2:40.

## Recorded full walkthrough (8:09, 2026-12-01)

A captioned, silent screen recording of the whole product, taken in one continuous browser take against the dev stack (API 8010, production web build on 3010) and the QNX 8.0 lab VM. Every terminal line is live output: guest commands run over the lab VM's ssh port, and the pipeline runs `mg.py qnx-demo`. Two live tap windows raised the alerts shown later in the take. The file is kept outside the repository. Devpost judges are only asked to watch 3 minutes, so cut it down with the timeline above, or upload the long version as a second, unlisted video.

| Time | Chapter |
|---|---|
| 0:00 | Title |
| 0:06 | Landing page: problem, outcomes, how it works, QNX proof, limits |
| 0:53 | How it connects: QNX guest, tap, header-only sanitizer, Zeek, forwarder, Lumen |
| 1:14 | QNX 8.0 guest live: `uname -a`, `pidin -p bedside-sim` (SCHED_RR priorities), `cat /dev/lumen-sim` (resource manager), start-up log |
| 1:39 | Sign-in dialog and the overview |
| 2:11 | The QNX device in inventory: static identity, approved baseline, observed peers |
| 2:38 | Live pipeline, burst mode: 30 s tap window, `payload_bytes=0`, Zeek, forwarder, worker, NET-004 |
| 4:09 | Live pipeline, new-port mode: NET-002 for a port outside the baseline |
| 5:39 | Alerts list and alert evidence (rule and version, separate confidences, source and receive time) |
| 6:30 | Network events and topology |
| 6:57 | Investigation detail |
| 7:23 | Sensors, audit history, system status |
| 7:50 | Limits and close |
