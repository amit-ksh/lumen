# QNX 8.0 synthetic bedside-device lab

Implements ADR-0065 points 1-4 and 6. Source: `qnx/bedside-sim/`, helper: `qnx/scripts/deploy-and-run.sh`. Recorded results: `docs/qnx-lab-evidence.md`.

## What it is, and is not

`bedside-sim` is a **synthetic** networked "bedside device" that runs on a QNX 8.0 guest in a lab. It is the monitored subject, so Lumen has something to observe without an agent on any device. It is not a medical device, not clinical software, not a Lumen agent, and it collects nothing. Waveform values are a labelled synthetic sine plus noise with no patient meaning. Packets carry a short ASCII marker (`LUMEN-SIM-SYNTH ...`); Lumen is not to inspect or store payloads. All destinations are lab addresses and reserved names (`*.lab.example`). Do not install it on real equipment or point it at real networks.

Nothing here claims Lumen runs on, or supports, real QNX medical devices. The hypervisor tap, sanitizer and Zeek import (ADR-0065 point 4, approved 2026-11-30) are described under "Lab tap workflow" below.

## Build

From a Windows cmd shell (QNX SDP 8.0 Windows host tools; default `C:\Users\<user>\qnx800`, or pass the SDP root as argument):

```
qnx\bedside-sim\build.bat
```

It runs `qcc -Vgcc_ntox86_64` and `-Vgcc_ntoaarch64le` with `-std=gnu11 -O2 -Wall -Wextra -lsocket -lm` and writes `qnx/bedside-sim/build/bedside-sim-x86_64` and `...-aarch64le` (git-ignored). It builds warning-clean on both. From WSL: `cmd.exe /c "$(wslpath -w qnx/bedside-sim/build.bat)"`.

## Deploy and run (WSL)

The guest runs under QEMU in WSL2 (`~/qnx-vm/start-qnx.sh status|start|stop`; ssh `qnxdev@127.0.0.1:2222`, lab credentials, `scp -O`).

```
qnx/scripts/deploy-and-run.sh --duration 90
```

It builds (set `SKIP_BUILD=1` to skip), copies the x86_64 binary to `/tmp/bedside-sim` in the guest, starts it in the background, then prints the log, `pidin -p bedside-sim` thread priorities and the status line. Extra arguments go to the simulator. Run `bedside-sim --help` for options: `--telemetry`, `--heartbeat`, `--ntp`, `--alt-peer`, `--new-port`, `--telemetry-ms`, `--heartbeat-s`, `--ntp-s`, `--dns-s`, `--device`, `--mode`, `--duration`. Without `--duration` it runs until SIGINT/SIGTERM, then shuts down cleanly.

Defaults (QEMU user-mode network, host = 10.0.2.2): UDP telemetry every 1 s to `10.0.2.2:5683`; TCP heartbeat every 30 s to `10.0.2.2:7400` (connect, one line, close); NTP query every 300 s to `10.0.2.2:123`; DNS lookup of `central.lab.example` every 60 s. Missing listeners are tolerated: refused connections and unanswered NTP are counted, not fatal.

## Scenario modes

Switch with `echo <mode> > /dev/lumen-sim` (resource manager) or, in the fallback below, `echo <mode> > /tmp/lumen-sim.ctl`. Read state with `cat /dev/lumen-sim` or `cat /tmp/lumen-sim.status`.

| mode | behaviour |
|---|---|
| `normal` | baseline traffic |
| `new-peer` | also sends the telemetry datagram to `--alt-peer` (default `10.0.2.2:6683`) |
| `new-port` | also sends it to `--new-port` (default 5999) on the telemetry host |
| `burst` | about 50x telemetry rate for 60 s, then reverts to `normal` |
| `unapproved-name` | resolves `unapproved.lab.example` every 10 s |

These are lab toggles so the existing deterministic rules (NET-00x, DNS-001) have something to explain, not attack tooling. Unknown modes are rejected (`EINVAL` on the device, logged on the FIFO).

The status line reports mode, packets sent, uptime, counters, and the actual scheduling priority/policy of each thread, read back with `pthread_getschedparam`.

## Privilege situation (read this)

Update: with the root-enabled lab image (`--users=root/lumenlab:qnxdev/qnxdev --root=yes`, lab-only credentials, see `docs/qnx-lab-evidence.md`) and `QNX_USER=root QNX_PASS=lumenlab`, the resource manager attaches at `/dev/lumen-sim` and `cat`/`echo` work (recorded). The paragraph below describes the original unprivileged `qnxdev` image, kept at `~/qnx-vm/output.nonroot-backup`.

On the provided guest, user `qnxdev` cannot attach a resource manager at any path (`/dev/lumen-sim`, `/tmp`, `/dev/shmem`, home): `resmgr_attach` returns `EPERM`, a self-grant of the path-space ability also fails, and `su root` is unavailable (root login disabled in the image). The guest was not modified. The simulator therefore falls back automatically to a FIFO (`/tmp/lumen-sim.ctl`, mode in) and status file (`/tmp/lumen-sim.status`, rewritten every 500 ms). The `/dev/lumen-sim` resource manager code is present and builds, but **has not been run on a guest**; with a privileged run (an image with root or the `PROCMGR_AID_PATHSPACE` ability granted to the user) it would attach at `/dev/lumen-sim` and the fallback is skipped. Changing guest security is the owner's decision.

## QNX features used and why

- **Threads with explicit real-time priorities** (`SCHED_RR`, via `pthread_attr_setinheritsched(EXPLICIT)`, policy and priority): sampler 30, sender 20, resmgr/control 15, housekeeping 10. This mirrors how a device separates time-critical sampling from slower network and housekeeping work. `pidin` shows the effective priorities (see evidence).
- **Timer pulse on a channel** (`ChannelCreate`, `ConnectAttach`, `timer_create` with `SIGEV_PULSE`, `MsgReceivePulse`): the 10 Hz sampler is driven by pulses at an explicit pulse priority, the native QNX way to run periodic work without signals. With `SIGEV_PULSE_PRIO_INHERIT` the receiver took the timer thread's priority instead (observed), hence the explicit value.
- **Resource manager** (`dispatch`, `iofunc`, `resmgr_attach`): a file-like control surface (`cat`/`echo`) for the device state, the QNX idiom for exposing a service. Unverified here, see above.

## Lab tap workflow (ADR-0065 point 4)

Lab only. The tap is QEMU `filter-dump` on the guest's user-mode netdev, the equivalent of a SPAN port on a virtual switch. There is no code for capturing real interfaces; the sanitizer reads one regular file path, nothing else.

```
TAP=1 ~/qnx-vm/start-qnx.sh start          # attaches filter-dump, maxlen=128, raw dumps in ~/qnx-vm/tap/raw (outside the repo, mode 700)
~/qnx-vm/start-qnx.sh tap-rotate           # object_del / object_add over the QEMU monitor: closes the current dump, opens a new one
~/qnx-vm/start-qnx.sh tap-loop 60          # rotate every 60 s for near-live use
python -m scripts.qnx_tap_sanitize <closed raw dump> --out-dir artifacts/qnx-tap/sanitized
python -m scripts.qnx_tap_import artifacts/qnx-tap/sanitized/<name>.sanitized.pcap     # or: scripts/mg.py qnx-tap-import <path>
```

Rotation choice: QEMU cannot rotate `filter-dump` itself, so the script deletes and recreates the filter object through the monitor socket (this closes the old file cleanly). Never sanitize the file named in `~/qnx-vm/tap/current`: it is still open. Packets between `object_del` and `object_add` (milliseconds) are not captured. A dump that holds only the 24-byte pcap header is refused (`no_packets`).

Guarantees of `scripts/qnx_tap_sanitize.py` (stdlib only, tests in `tests/test_qnx_tap_sanitize.py`):

- Reads a classic libpcap file (both byte orders, micro or nanosecond); pcapng is refused. Input is capped (64 MiB, 500,000 packets, 256 KiB per record) and must be a regular file (no symlink, device or directory).
- Accepts only Ethernet II (one optional 802.1Q tag), IPv4 and IPv6 (hop-by-hop and destination-options headers are skipped; other extension headers are refused) carrying TCP, UDP, ICMP or ICMPv6, plus ARP. ARP carries no transport header and is validated, then dropped and counted in the manifest. Anything else, any bad header length, any IP fragment, a truncated transport header, or a record whose `orig_len` is less than its captured length is a refusal: exit status 1 and nothing written. One bad frame refuses the whole file.
- Cuts every accepted frame exactly at the end of its transport header (TCP data offset including options, UDP 8, ICMP/ICMPv6 8) with `incl_len` reduced and `orig_len` kept, so Zeek still sees packet sizes. Then it re-walks its own output, counts bytes beyond each transport header, and refuses unless that count is 0. `maxlen=128` in QEMU is only a first truncation; a frame whose transport header does not fit in it (for example IP options plus maximal TCP options) is refused, never guessed. Raise `TAP_MAXLEN` if that ever happens.
- Writes `<name>.sanitized.pcap` and `<name>.sanitized.manifest.json` atomically (`source: qnx-lab-tap`, `lab_only`, `payload_bytes: 0`, sha256 of the output and of the input, packet count, first/last packet time, protocol counts, ARP frames dropped), and only then deletes the raw dump. `--keep-raw` is for debugging and is off by default.

`scripts/qnx_tap_import.py` (`mg.py qnx-tap-import`) refuses unless the file is named `*.sanitized.pcap`, its manifest says `source: qnx-lab-tap`, `lab_only: true`, `payload_bytes: 0`, the manifest sha256 equals the file's, and a re-walk of the capture finds zero bytes beyond transport headers. It then runs the pinned `strict-metadata-v1` Zeek container exactly as `mg pcap-source` does (no network, read-only, capabilities dropped, analyzer inventory checked, only `conn.log` accepted), validates each connection record against the reviewed contract, and writes `data/generated/qnx-tap/<sha256 prefix>/connections.jsonl` plus `import.json`. It never contacts the API. The pinned image is `zeek/zeek:9.0.1@sha256:524cb0ce...`; it must be present locally (`docker pull` by digest once).

Known caveats: Zeek's byte counters (`orig_bytes`, `orig_ip_bytes`) come from IP/UDP length fields, so they are non-zero even though no payload was captured; the reviewed-catalog path rejects non-zero counters, so the `qnx_lab_tap` source kind accepts them as header-derived sizes (ADR-0065 implementation note). A long flow that spans a rotation appears as one conn.log record per dump. The operator's own ssh deploy channel is visible in the tap as tcp/22 flows. Network metadata (addresses, ports, timing) is still sensitive in real settings; here it is all synthetic lab data.

## Limits

Synthetic and lab only; single-shot demo quality (no config file, no auth on the control path, fixed 10 Hz sampling); `new-peer` varies the port on the same host because slirp has no second lab address; the aarch64 binary is built but never run.

## Lumen pipeline (tap to events and alerts)

One-time: `mg.py infra-up`, `db-migrate`, `seed-demo`, `seed-qnx-lab` (adds the device "QNX bedside simulator (lab)" at 10.0.2.15, its baseline, the lab tap sensor with its own credential file, and the two opt-ins that the server requires). Run `mg.py api`, `mg.py worker-follow`, the VM with `TAP=1`, and optionally `mg.py web`.

Per run, one command (Windows; drives WSL through `wsl.exe`):

```
python scripts/mg.py qnx-demo --mode burst --window 30      # modes: normal new-peer new-port burst unapproved-name
```

It sets the mode over ssh, opens a fresh tap window, waits, closes it, sanitizes, runs the Zeek import, runs `lumen_forwarder --qnx-tap <id>`, drains the worker and prints events and alerts read through the authenticated API. The ssh channel is kept outside the window, so tcp/22 never enters the evidence. Details: ADR-0065 implementation note.

QEMU 10.2.1 timestamps each rotated dump using virtual uptime added to the RTC-derived time at filter creation. `qnx-demo` brackets each window with host UTC and compares the bounds with the first and last retained packet times. It adds the midpoint of the resulting offset interval, rounded to the nearest second, to each packet timestamp. The sanitizer records the signed offset, the calculation and the original packet times in the manifest, and the importer carries them into `import.json`. This estimates source time within the measured window. Lumen still stores source and receive time separately and applies the same skew threshold. [Measured burst run](qnx-lab-evidence.md#update-2026-11-30-rotated-tap-clock)

For a manually rotated dump, record host UTC just before opening and just after closing the window. `python -m scripts.qnx_tap_sanitize <raw> --measure-clock-offset <host-open-utc> <host-close-utc>` reports the estimated offset and measurement without writing a capture. Pass both values to `--clock-offset-seconds` and `--clock-offset-measurement` when sanitizing. Measure each dump independently.
