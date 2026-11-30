# ADR-0065 - QNX 8.0 synthetic bedside-device lab

- Status - Accepted 2026-11-30. The product owner directed QNX 8.0 use for the QNX Global Hackathon 2026 and explicitly approved the point 4 hypervisor tap (lab QEMU VM only, synthetic traffic, header-only, raw dumps deleted; real interfaces stay gated).
- Builds on ADR-0002 (passive Zeek metadata), ADR-0020 (pinned offline Zeek profile), ADR-0049 (reviewed synthetic PCAP source) and ADR-0064 (Lumen).

## Context

The hackathon requires a working project that runs on or targets QNX 8.0 (hardware or QEMU). Lumen is agentless by design: AGENTS.md forbids an agent on monitored devices, target-image changes on real devices, and unverified QNX claims. A lab environment is available: QNX SDP 8.0 (Windows host tools, GCC 12.2.0) and a QNX 8.0 x86_64 guest under QEMU/KVM in WSL2, verified on 2026-11-30 by running a cross-compiled binary (`uname`: QNX 8.0.0 x86pc x86_64).

## Decision

1. **A synthetic device, not an agent.** `qnx/bedside-sim` is a small C program built with QNX `qcc` for QNX 8.0 (x86_64, and aarch64 where it builds). It represents a *synthetic* networked bedside device in a lab and is itself the monitored subject. It never monitors anything, collects nothing from a real device, and is never installed on a real device. Lumen still runs no code on the device it watches.
2. **QNX-specific design, shown honestly.** The simulator uses QNX native primitives where they fit: a resource manager (`/dev/lumen-sim`) to read state and switch the lab scenario, channels/pulses for timer-driven work, and distinct real-time thread priorities (SCHED_FIFO/RR) for its sampler, sender and housekeeping threads. All values are synthetic, generated numbers with no patient meaning.
3. **Synthetic traffic only.** Destinations are lab addresses and reserved names (`*.example`, RFC 2606/6761) inside the QEMU network. Traffic: periodic telemetry to a lab "central station" listener, a heartbeat, NTP and DNS for reserved names. Optional *scenario modes* (new peer, new port, volume burst, unapproved reserved name) exist so the existing deterministic rules (NET-00x, DNS-001) have something to explain. The modes are lab toggles, not attack tooling.
4. **Hypervisor tap, header-only (approved 2026-11-30).** The device's traffic is observed outside the device by QEMU `filter-dump` on the guest's netdev, the lab equivalent of a SPAN port. A host-side sanitizer rewrites each dump to a payload-free PCAP (it truncates every frame at the end of its L4 header and refuses anything it cannot parse), records `payload_bytes: 0` and a sha256, and only then passes it to the pinned header-only Zeek profile and the existing forwarder. Raw dumps live in an ignored lab directory, are deleted after sanitizing, and are never committed. Live capture of real interfaces stays gated as before.
5. **Stretch (optional).** A Lumen gateway forwarder running natively on a second QNX VM. It is not required for the submission and has its own review if attempted.
6. **Claims.** Everything said about QNX has to be backed by a recorded run (build output, guest `uname`, `pidin` thread priorities, end-to-end alert). Lumen does not claim to run on QNX devices or to support real QNX medical devices.

## Consequences

- The demo shows a real QNX 8.0 workload and Lumen explaining its traffic, with no agent and no payload.
- New code paths: the simulator (C, QNX), a QEMU lab runner, a sanitizer and a lab importer. Each gets tests: the sanitizer is tested on host with fixture frames, including payload-bearing ones that must be stripped and malformed ones that must be refused.
- Risk R-046 (docs/12-risk-register.md): lab-tap code could be pointed at a real interface. Mitigation: it reads only QEMU dump files from the lab directory, there is no interface-capture code, and the documentation says lab only.
- Implementation facts (2026-11-30): the lab image needed `--users=root/<lab password>` for root (`--root=yes` only stops services dropping privilege); as root the point 2 resource manager attaches and was verified. The sanitizer drops (and counts) ARP, skips IPv6 hop-by-hop/destination options and keeps `orig_len`; Zeek's byte counters therefore stay non-zero (derived from IP/UDP length fields). `mg qnx-tap-import` stops before the API.
