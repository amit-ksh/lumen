# QNX lab evidence (ADR-0065 points 1-3, 6)

Recorded 2026-11-30 (guest clock 2026-11-30, host WSL clock 06:13 UTC). Everything below is copied from real runs; excerpts are verbatim, with only blank lines and unrelated output removed. Nothing here is a claim that Lumen runs on, or supports, real QNX medical devices. Scope: the synthetic simulator, and (in the 2026-11-30 later update at the end) the tap, sanitizer and Zeek import.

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

- ~~`/dev/lumen-sim` resource manager attach~~ now verified, see the later update.
- aarch64 execution.
- Packet-level capture and Zeek processing are now recorded in the later update; the API/UI end to end alert is not.
- `new-peer` uses the same host (10.0.2.2) with an alternate port, since slirp offers no second lab address; a genuinely new IP peer is not demonstrated.

## Update 2026-11-30 (later): root-enabled lab image, resource manager verified, tap run

Supersedes the "not exercised" statements above for the resource manager. The `qnxdev` result above stays as recorded history.

### Root-enabled lab image

`mkqnximage` documents `--root=[yes|no]` as "if no, have services drop root after start-up" (it does not enable root login). Root login by password is permitted by the image's sshd config (`PermitRootLogin yes` unless `--ssh-ident` is used) and the root password comes from `--users`. New image, built in a separate directory (`C:\Users\<user>\qnx-vm-root`) so the previous one stayed untouched:

```
mkqnximage --type=qemu --arch=x86_64 --ssh-ident=none --hostname=lumen-qnx --ram=1G --cpu=2 --users=root/lumenlab:qnxdev/qnxdev --root=yes --noprompt
Options with non-default values:
--root='yes'
--users='root:qnxdev'
```

The lab-only credentials are `root` / `lumenlab` and `qnxdev` / `qnxdev` (a QEMU user-mode guest, reachable only via `127.0.0.1:2222`). The previous image is kept at `~/qnx-vm/output.nonroot-backup` (WSL). `start-qnx.sh` paths are unchanged. Guest after the swap: `QNX lumen-qnx 8.0.0 2026/10/30-09:10:05EDT x86pc x86_64`, `uid=0(root) gid=0(root)`.

### Resource manager (ADR-0065 point 2), run as root

Run: `SKIP_BUILD=1 QNX_USER=root QNX_PASS=lumenlab qnx/scripts/deploy-and-run.sh --duration 600`.

```
bedside-sim: SYNTHETIC lab simulator v1 starting (not a medical device)
bedside-sim: resource manager attached at /dev/lumen-sim
     pid tid name                         prio STATE          Blocked
  733205   1 tmp/bedside-sim               10r SIGWAITINFO
  733205   2 tmp/bedside-sim               15r RECEIVE        2
  733205   3 tmp/bedside-sim               30r RECEIVE        1
  733205   4 tmp/bedside-sim               20r CONDVAR        (0x4302e79468)
  733205   5 tmp/bedside-sim               10r CONDVAR        (0x4302e79468)
```

Then, over ssh as root (`cat`/`echo` on the device node):

```
crw-rw-rw-  1 root root 0,   1 2026-11-30 06:32 /dev/lumen-sim
--- cat
lumen-sim synthetic=1 v1 mode=normal uptime_s=10 packets_sent=11 ... mode_changes=0 prio(policy): sampler=30/RR sender=20/RR housekeeping=10/RR resmgr=10/RR
--- echo burst
rc=0
lumen-sim synthetic=1 v1 mode=burst uptime_s=11 packets_sent=59 ... mode_changes=1 ...
--- echo bogus
rc=1
--- echo normal
lumen-sim synthetic=1 v1 mode=normal uptime_s=12 packets_sent=61 ... mode_changes=2 ...
bedside-sim: mode -> burst
bedside-sim: mode -> normal
ls: /tmp/lumen-sim.ctl: No such file or directory
```

`cat` reads the status, `echo burst` switches the mode (packets_sent jumped 11 to 59 in a second), an unknown mode is rejected (`echo` exits 1), and the FIFO fallback was not created. One oddity, not investigated: the status line reports `resmgr=10/RR` while `pidin` shows the resource-manager thread at 15r; the status is assembled by a different thread than the one that serves the request, so treat the `resmgr=` field in the status line as unreliable. `pidin` is the authority.

### Tap (ADR-0065 point 4): QEMU filter-dump, rotation, sanitizer, Zeek

`qnx/scripts/start-qnx.sh` (installed as `~/qnx-vm/start-qnx.sh`) with `TAP=1 start` added `-object filter-dump,id=lumentap,netdev=net0,file=~/qnx-vm/tap/raw/<UTC timestamp>.pcap,maxlen=128`. `tap-rotate` ran `object_del lumentap` then `object_add filter-dump,...` over the QEMU monitor socket, which closed each dump cleanly and opened a new one:

```
lab tap ON (lab VM netdev only): /home/<user>/qnx-vm/tap/raw/20261130T063622.pcap
closed: /home/<user>/qnx-vm/tap/raw/20261130T063622.pcap
open:   /home/<user>/qnx-vm/tap/raw/20261130T063704.pcap
closed: /home/<user>/qnx-vm/tap/raw/20261130T063704.pcap
open:   /home/<user>/qnx-vm/tap/raw/20261130T063716.pcap
```

Session: boot and normal (file 1), `echo burst` for 12 s (file 2), `echo new-port` for 15 s (file 3). Sanitizing each closed dump with `python -m scripts.qnx_tap_sanitize <raw>` (the raw file is deleted on success):

| dump | result | packets | by protocol | payload_bytes |
|---|---|---|---|---|
| file 1, first try | `refused: unsupported_protocol; nothing was written` (IPv6 hop-by-hop MLD from the guest, protocol 0) | | | |
| file 1, after the sanitizer learned hop-by-hop/destination-option headers | sanitized, 11 ARP frames dropped and counted | 508 | tcp 434, udp 34, icmp 33, icmpv6 7 | 0 |
| file 2 (burst) | sanitized | 1169 | tcp 41, udp 564, icmp 564 | 0 |
| file 3 (new-port) | sanitized | 124 | tcp 42, udp 41, icmp 41 | 0 |

The ICMP packets in files 2 and 3 are the host's port-unreachable replies to telemetry datagrams that had no listener; ICMP errors normally quote the offending datagram and the sanitizer cuts them at 8 bytes. A manifest, file 2 (hashes shortened to 16 hex digits):

```
{
  "arp_frames_dropped": 0,
  "first_packet_time": "2026-11-30T06:37:45.688329Z",
  "input_sha256": "d0f4b80b25fdb30f…",
  "lab_only": true,
  "last_packet_time": "2026-11-30T06:37:57.887964Z",
  "manifest_version": 1,
  "output_bytes": 68346,
  "packet_count": 1169,
  "payload_bytes": 0,
  "protocols": { "icmp": 564, "tcp": 41, "udp": 564 },
  "sha256": "71ebd9ef7984cfa7…",
  "source": "qnx-lab-tap",
  "synthetic": true
}
```

A search of all three sanitized files for the simulator marker `LUMEN` found 0 matches. `python -m scripts.qnx_tap_import <sanitized.pcap>` (pinned `zeek/zeek:9.0.1@sha256:524cb0ce...249dd0`, profile `strict-metadata-v1`, pulled by digest on 2026-11-30 because it was not present locally) produced:

| sanitized dump | conn.log records | notes |
|---|---|---|
| file 1 (boot, normal) | 27 | udp/5683 1 (29 packets, orig_pkts), tcp/7400 1 (REJ), tcp/22 12 (the operator's own ssh deploy channel), udp/53, 123, 67, 68, icmp/133,134,136,3,0 |
| file 2 (burst) | 4 | udp/5683 1 flow with orig_pkts 564 in 12 s, tcp/7400 1, tcp/22 1, icmp/3 1 |
| file 3 (new-port) | 5 | udp/5683 1 (orig_pkts 25), **udp/5999 1 (orig_pkts 16)**, tcp/22 1, icmp/3 1, icmp/0 1 |

The burst shows as 564 packets in 12 s on one flow against 25 to 29 for normal telemetry, and the new port as an extra flow to udp/5999. Observation: Zeek's `orig_bytes`/`orig_ip_bytes` are non-zero (for example 26784 and 42576 for the burst flow) because Zeek derives them from the IP and UDP length fields, not from captured bytes; nothing was captured past the transport header. The existing reviewed-catalog path (`zeek_verify.records`) rejects `orig_bytes` other than 0 or null, so a path-based forwarder mode needs an explicit decision about volume counters. Nothing was sent to the API.

## Tap to Lumen end to end (2026-11-30, worktree claude/qnx-ingest)

Setup: `seed-demo`, `seed-qnx-lab` (migration `0057_qnx_lab_tap`), API on 8011, `worker-follow`, web on 3011, simulator as root (`SKIP_BUILD=1 QNX_USER=root QNX_PASS=lumenlab qnx/scripts/deploy-and-run.sh --duration 600`; binary copied from the identical-source program worktree build).

Normal session (manual steps: rotate, sanitize, `mg.py qnx-tap-import`, `lumen_forwarder --qnx-tap 584cf4ae30e9706c --api-port 8011`): sanitized 52 packets, `payload_bytes` 0; Zeek 3 conn records (udp/5683, tcp/7400 REJ, icmp/3); forwarder `{"status": "complete", ..., "mode": "qnx_lab_tap"}`; 3 events, 2 attributed to the device (the ICMP error row has origin 127.0.0.1, identity unknown), 0 matched rules. Running the forwarder again, and again after deleting its checkpoint directory, left 3 events and 1 source session (re-registration `existing`, rows `duplicate`).

Scripted sessions (`mg.py qnx-demo`, window 30 s):

| mode | packets | `payload_bytes` | conn records | events for device | alerts |
|---|---|---|---|---|---|
| new-port | 124 | 0 | 6 (udp/5999, udp/5683, udp/53, tcp/7400, icmp) | 4 | NET-002 medium, high evidence, high identity, responder 10.0.2.2:5999/udp |
| burst | 2850 | 0 | 3 | 2 | NET-004 medium (udp/5683 flow, orig_bytes 69064 against the 32768 limit) |

Database after the three imports: 12 events, 3 `qnx_lab_tap` source sessions (`tap_payload_bytes` 0 on each), alerts NET-002 x1 and NET-004 x1 (no NET-001, no NET-003, no DNS-001, for the reasons in the ADR note). API read-back (admin session): device `QNX bedside simulator (lab)`, events with `identity_confidence high`, `time_quality skew_suspected`, source and receive times different. The alerts page also shows SYS-001 heartbeat-gap alerts, which are telemetry gaps for the lab sensors (heartbeats are sent once per forwarder run), not device findings. Screenshots (ignored, local): `artifacts/qnx-evidence/alerts.png`, `devices.png`, `events.png` from the web app on 3011.

Observed clock offset: pcap timestamps were 28 to 36 minutes ahead of the host clock (for example first packet 07:36:40Z for a dump opened at 07:06:31Z). Cause not investigated; Lumen keeps source and receive time separately and flags the events `skew_suspected`.

Not proven: a real second lab peer, NET-003 and DNS-001 from tap data, the symlink-refusal unit test on this Windows host (skipped, no symlink privilege).

## Update 2026-11-30: rotated tap clock

QEMU reports `10.2.1 (Debian 1:10.2.1+ds-1ubuntu3.3)`. In a separate temporary `filter-dump` limited to the 14-byte Ethernet header on the lab netdev, a two-second probe measured the following. The bracket uses WSL UTC.

```text
Windows UTC: 2026-11-30T11:31:24.762796+00:00
WSL UTC: 2026-11-30T11:31:24Z
QNX UTC: Mon Nov 30 11:31:21 GMT 2026
QEMU command line: no explicit -rtc
open bracket start: 2026-11-30T11:31:25.612378047Z
open bracket end: 2026-11-30T11:31:25.637265202Z
close bracket start: 2026-11-30T11:31:27.652005644Z
close bracket end: 2026-11-30T11:31:27.670469443Z
first pcap packet: 2026-11-30T16:26:28.014133+00:00 caplen: 14
Windows UTC: 2026-11-30T11:31:27.794039+00:00
```

Windows and WSL agreed to the second. QNX was about four seconds behind, and the PCAP was about 4 hours 55 minutes ahead. QEMU initializes each filter's epoch from the RTC-derived time at creation and adds `QEMU_CLOCK_VIRTUAL` to it. For a rotated filter this adds elapsed VM time again. The clocks were already close, so a WSL resync or a guest RTC change would leave that addition in place. The lab runner estimates a signed correction from the host UTC bracket for each closed window. It passes that value explicitly to the sanitizer, which keeps the measurement and original first and last packet times in the import evidence. [QEMU 10.2.1 filter-dump source](https://raw.githubusercontent.com/qemu/qemu/v10.2.1/net/dump.c)

`python scripts/mg.py qnx-demo --mode burst --window 30` against the isolated API on 8012 produced these lines. The bounds apply before whole-second rounding.

```text
== tap window open 20261130T112902.pcap for 30s
== tap window closed 20261130T112902.pcap
== tap clock offset: -17559 s; Host UTC bracket 2026-11-30T11:29:02.716304+00:00 to 2026-11-30T11:29:33.499022+00:00; raw PCAP 2026-11-30T16:21:42.350989Z to 2026-11-30T16:22:12.816271Z; offset bounds -17559.635 to -17559.317 s before rounding
== sanitized: packets=2822 payload_bytes=0 protocols={'icmp': 1410, 'tcp': 2, 'udp': 1410}
== zeek import c97401b4d1ea8156: connections=3 ports={'icmp/3': 1, 'tcp/7400': 1, 'udp/5683': 1}
== API: 2 events attributed to 'DEV-QNX-SIM-01' in this import
== API time_quality: {'normal': 3}
   alert NET-004 severity=medium matches=1 :: Recorded connection volume exceeded approved limit
```
