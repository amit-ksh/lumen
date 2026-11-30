# QNX lab evidence (ADR-0065 points 1-3, 6)

Recorded 2026-11-30 (guest clock 2026-11-30, host WSL clock 06:13 UTC). Everything below is copied from real runs; excerpts are verbatim, with only blank lines and unrelated output removed. Nothing here is a claim that Lumen runs on, or supports, real QNX medical devices. Scope: the synthetic simulator only. The hypervisor tap and sanitizer (ADR-0065 point 4) are not built.

## Environment

- Guest: `QNX lumen-qnx 8.0.0 2026/10/30-09:10:05EDT x86pc x86_64`, user `uid=1000(qnxdev) gid=1000(qnxdev)`, QEMU/KVM in WSL2 Ubuntu, QEMU user-mode networking (guest 10.0.2.15, host 10.0.2.2).
- Toolchain: QNX SDP 8.0, `qcc -Vgcc_ntox86_64` and `-Vgcc_ntoaarch64le` (GCC 12.2.0), flags `-std=gnu11 -O2 -Wall -Wextra`.

## Build (qnx/bedside-sim/build.bat)

```
[x86_64]
[aarch64le]
build ok
```

No compiler warnings or errors were printed for either target. `file` on the aarch64 output: `ELF 64-bit LSB pie executable, ARM aarch64 ... interpreter /usr/lib/ldqnx-64.so.2`. The aarch64 binary was only built, never executed (no aarch64 guest).

## Resource manager privilege result (negative result)

As `qnxdev`, `resmgr_attach` is refused for every path tried, and a self-grant of the path-space ability fails. Output of a probe program (`rmprobe.c`, not committed) on the guest:

```
/dev/lumen-sim -> -1 Operation not permitted
/dev/shmem/lumen-sim -> -1 Operation not permitted
/data/home/qnxdev/lumen-sim -> -1 Operation not permitted
/tmp/lumen-sim -> -1 Operation not permitted
/data/var/tmp/lumen-sim -> -1 Operation not permitted
/lumen-sim -> -1 Operation not permitted
/dev/shmem -> -1 Operation not permitted
procmgr_ability self-grant -> 1 Operation not permitted
```

`su root` fails (`su: Authentication error`); the guest image was built with root login disabled (`OPT_ROOT='no'`). The guest security configuration was not changed. Consequence: **the `/dev/lumen-sim` resource manager code builds and starts but has not been exercised on a running guest** (no privilege to attach). The simulator therefore ran its documented fallback (FIFO `/tmp/lumen-sim.ctl` for modes, `/tmp/lumen-sim.status` for the status line). The `io_read`/`io_write` handlers in `bedside_sim.c` remain unverified until someone runs it with path-space privilege.

## 90 s run with every mode toggled

Command (WSL), listeners on 5683/6683/5999 UDP, 12300 UDP (NTP-style, replies), 7400 TCP running on the host side:

```
qnx/scripts/deploy-and-run.sh --duration 90 --ntp 10.0.2.2:12300 --ntp-s 30
```

Log at start (stderr of the simulator):

```
bedside-sim: SYNTHETIC lab simulator v1 starting (not a medical device)
bedside-sim: resmgr_attach(/dev/lumen-sim) failed: Operation not permitted
bedside-sim: FALLBACK control: write modes to /tmp/lumen-sim.ctl, read status from /tmp/lumen-sim.status
```

`pidin -p bedside-sim` 3 s after start (tid 1 main, 2 control/resmgr thread, 3 sampler, 4 sender, 5 housekeeping; `r` = SCHED_RR):

```
     pid tid name                         prio STATE          Blocked
 2060309   1 tmp/bedside-sim               10r SIGWAITINFO
 2060309   2 tmp/bedside-sim               15r SIGWAITINFO
 2060309   3 tmp/bedside-sim               30r RECEIVE        1
 2060309   4 tmp/bedside-sim               20r CONDVAR        (0x49a1839468)
 2060309   5 tmp/bedside-sim               10r CONDVAR        (0x49a1839468)
```

(A first run, before the sampler's timer pulse was given an explicit priority, showed the sampler at `10r`: with `SIGEV_PULSE_PRIO_INHERIT` the receiving thread adopted the pulse's priority. The fix is in the committed source.)

Status line right after start:

```
lumen-sim synthetic=1 v1 mode=normal uptime_s=3 packets_sent=4 udp_errors=0 alt_peer=0 new_port=0 tcp_ok=1 tcp_refused=0 tcp_fail=0 ntp_q=1 ntp_r=1 dns_q=1 dns_fail=1 samples=35 mode_changes=0 prio(policy): sampler=30/RR sender=20/RR housekeeping=10/RR resmgr=15/RR
```

Mode toggles (`echo <mode> > /tmp/lumen-sim.ctl` over ssh, status read 8 s later) and host listener counts:

| step | status line excerpt | host listener counts |
|---|---|---|
| new-peer | `mode=new-peer ... packets_sent=22 alt_peer=9` | udp/5683 12, udp/6683 8 |
| new-port | `mode=new-port ... packets_sent=40 alt_peer=9 new_port=9` | udp/5683 21, udp/5999 8, udp/6683 9 |
| burst | `mode=burst ... packets_sent=420` | udp/5683 395 (was 21 eight seconds earlier) |
| unapproved-name | `mode=unapproved-name ... dns_q=2 dns_fail=2 tcp_ok=2 ntp_q=2 ntp_r=2` | tcp/7400 2, udp/12300 2 |
| normal | `mode=normal ... packets_sent=452 mode_changes=5` | udp/5683 434 |

Burst rate: 374 extra telemetry datagrams in about 8 s (roughly the intended 50x of 1/s). The burst mode reverts to normal by itself after 60 s (code path not waited out in this run; the run toggled away manually).

End of run, simulator log:

```
bedside-sim: mode -> new-peer
bedside-sim: mode -> new-port
bedside-sim: mode -> burst
bedside-sim: mode -> unapproved-name
bedside-sim: mode -> normal
bedside-sim: fallback: ignoring unknown mode
bedside-sim: duration of 90 s elapsed
bedside-sim: final: lumen-sim synthetic=1 v1 mode=normal uptime_s=90 packets_sent=496 udp_errors=0 alt_peer=9 new_port=9 tcp_ok=3 tcp_refused=0 tcp_fail=0 ntp_q=3 ntp_r=3 dns_q=3 dns_fail=3 samples=900 mode_changes=5 prio(policy): sampler=? sender=? housekeeping=? resmgr=?
bedside-sim: clean shutdown
```

(`sampler=?` etc. in the final line is expected: the threads are already joined.) `pidin -p bedside-sim` afterwards listed no process and the fallback files were removed.

Final host listener counts (all arrived through QEMU user-mode networking, so the source address seen by the host is 127.0.0.1):

```
tcp/7400 3
udp/12300 3
udp/5683 478
udp/5999 9
udp/6683 9
first udp/5683 ... b'LUMEN-SIM-SYNTH v1 seq=0 val=0.000 mode=normal'
first tcp/7400 ... b'LUMEN-SIM-SYNTH heartbeat v1 up_s=0\n'
first udp/6683 ... b'LUMEN-SIM-SYNTH v1 seq=37 val=-1.145 mode=new-peer'
first udp/5999 ... b'LUMEN-SIM-SYNTH v1 seq=124 val=0.974 mode=new-port'
```

Notes: 900 samples in 90 s confirms the 10 Hz timer pulses. All DNS lookups of `*.lab.example` failed (`dns_fail` equals `dns_q`), which is expected for reserved names; the resolver still sent the queries (not captured here; the packet-level proof belongs to the later tap work). The NTP exchange is a query/reply against a stub listener, not a real time source, and the simulator never sets the system clock.

## Missing listeners (ECONNREFUSED handling), SIGTERM

No listeners, SIGTERM after 6 s: `/tmp/bedside-sim --heartbeat 10.0.2.2:7499 --telemetry 10.0.2.2:5700 --ntp 10.0.2.2:12399 --ntp-s 3`

```
lumen-sim synthetic=1 v1 mode=normal uptime_s=5 packets_sent=6 udp_errors=0 ... tcp_ok=0 tcp_refused=1 tcp_fail=0 ntp_q=2 ntp_r=0 dns_q=1 dns_fail=1 samples=55 ...
bedside-sim: signal 15 received
bedside-sim: clean shutdown
```

The refused TCP connect is counted without a crash; the unanswered NTP queries are counted (`ntp_r=0`); shutdown on SIGTERM is clean. SIGINT uses the same path but was not separately run.

## Not verified

- `/dev/lumen-sim` resource manager attach and its read/write handlers (no privilege; see above).
- aarch64 execution.
- Packet-level capture of the traffic, DNS packets on the wire, and any Zeek/Lumen processing (ADR-0065 point 4, awaiting owner approval).
- `new-peer` uses the same host (10.0.2.2) with an alternate port, since slirp offers no second lab address; a genuinely new IP peer is not demonstrated.
