# QNX 8.0 synthetic bedside-device lab

Implements ADR-0065 points 1-3 and 6. Source: `qnx/bedside-sim/`, helper: `qnx/scripts/deploy-and-run.sh`. Recorded results: `docs/qnx-lab-evidence.md`.

## What it is, and is not

`bedside-sim` is a **synthetic** networked "bedside device" that runs on a QNX 8.0 guest in a lab. It is the monitored subject, so Lumen has something to observe without an agent on any device. It is not a medical device, not clinical software, not a Lumen agent, and it collects nothing. Waveform values are a labelled synthetic sine plus noise with no patient meaning. Packets carry a short ASCII marker (`LUMEN-SIM-SYNTH ...`); Lumen is not to inspect or store payloads. All destinations are lab addresses and reserved names (`*.lab.example`). Do not install it on real equipment or point it at real networks.

Nothing here claims Lumen runs on, or supports, real QNX medical devices. The hypervisor tap and sanitizer (ADR-0065 point 4) are not implemented; they await owner approval.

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

On the provided guest, user `qnxdev` cannot attach a resource manager at any path (`/dev/lumen-sim`, `/tmp`, `/dev/shmem`, home): `resmgr_attach` returns `EPERM`, a self-grant of the path-space ability also fails, and `su root` is unavailable (root login disabled in the image). The guest was not modified. The simulator therefore falls back automatically to a FIFO (`/tmp/lumen-sim.ctl`, mode in) and status file (`/tmp/lumen-sim.status`, rewritten every 500 ms). The `/dev/lumen-sim` resource manager code is present and builds, but **has not been run on a guest**; with a privileged run (an image with root or the `PROCMGR_AID_PATHSPACE` ability granted to the user) it would attach at `/dev/lumen-sim` and the fallback is skipped. Changing guest security is the owner's decision.

## QNX features used and why

- **Threads with explicit real-time priorities** (`SCHED_RR`, via `pthread_attr_setinheritsched(EXPLICIT)`, policy and priority): sampler 30, sender 20, resmgr/control 15, housekeeping 10. This mirrors how a device separates time-critical sampling from slower network and housekeeping work. `pidin` shows the effective priorities (see evidence).
- **Timer pulse on a channel** (`ChannelCreate`, `ConnectAttach`, `timer_create` with `SIGEV_PULSE`, `MsgReceivePulse`): the 10 Hz sampler is driven by pulses at an explicit pulse priority, the native QNX way to run periodic work without signals. With `SIGEV_PULSE_PRIO_INHERIT` the receiver took the timer thread's priority instead (observed), hence the explicit value.
- **Resource manager** (`dispatch`, `iofunc`, `resmgr_attach`): a file-like control surface (`cat`/`echo`) for the device state, the QNX idiom for exposing a service. Unverified here, see above.

## Limits

Synthetic and lab only; single-shot demo quality (no config file, no auth on the control path, fixed 10 Hz sampling); `new-peer` varies the port on the same host because slirp has no second lab address; the aarch64 binary is built but never run; no packet capture or Lumen processing is wired up yet.
