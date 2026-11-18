# 08 — Sensor and Zeek Integration

## Decision

Zeek is the primary MVP network metadata engine. Do not build a custom packet parser. Do not deploy Zeek and Suricata together in MVP unless a documented requirement proves the added complexity is necessary. Suricata is a potential later IDS/signature source.

## MVP source

[ADR-0010](adr/ADR-0010-strict-metadata-sensor-profile.md) requires disabling application payload analyzers, not merely unwanted logs. Live support stays unverified until the exact minimal profile passes analyzer/sentinel checks. conn.log can appear only after connection termination/timeout; post-commit detection latency is distinct from capture-to-alert delay. Fixture mode states its actual provenance.

- `conn.log` in JSON format.
- `dns.log` disabled by default because hostnames/queries can reveal sensitive information and are unnecessary for first end-to-end demo.
- No packet payload retention or forwarding.
- No raw PCAP upload to API.

## Replay vs live capture

**Replay mode** is default for dev, CI and portable demo. It is reproducible and avoids NIC permission/switch configuration requirements.

**Live capture mode** requires dedicated Linux host/VM and documented isolated capture point. Hospital SPAN/TAP requires customer network/security/biomedical change approval; do not configure it for hackathon.

## Coverage limitations

A SPAN/TAP only sees traffic delivered to that point. It may miss east-west traffic on other switches, wireless, other VLANs, bypass paths or packets dropped under oversubscription. Document sensor/version, interface/capture point, VLAN/subnet scope, expected segments, clock source, known drops, and capture window. Never claim 100% coverage without evidence. No traffic is not evidence of device safety.

## Forwarder requirements

- Tail JSONL using file identity and byte-offset checkpoint.
- Handle log rotation and truncated final line.
- Process line-by-line; malformed record must not crash service.
- Bound batch count/body size.
- Retry network errors/5xx with exponential backoff and jitter; do not retry permanent auth/schema errors forever.
- API reports accepted, duplicate and rejected counts.
- Write bounded/redacted dead-letter records.
- Restart/replay safely through server-side idempotency.

## Sensor identity

Use one server-issued high-entropy token per sensor for MVP. API maps token to sensor/tenant. Hash at rest; rotate/revoke; do not trust request-body IDs. TLS required outside local dev. mTLS/customer PKI may be evaluated later.

The [credential/heartbeat checkpoint](35-sensor-credentials-and-heartbeat.md) now implements this server boundary, current registry APIs and durable contact receipts. A recent authenticated heartbeat is contact only; capture state/version/drop/backlog are reported and nullable, not independently measured visibility. Old ACK retries cannot refresh contact. `fixture`/`pcap_replay`/`live` are declared registry modes; registering one does not start or verify capture. Source-session/Zeek ingestion/forwarder, analyzer verification and SYS-001 workers remain pending. No raw credential retrieval endpoint exists; lost creation/rotation replies require explicit reissue at the current version.

## Device identity

The [reviewed source checkpoint](40-reviewed-source-sessions.md), [batch ingestion](42-durable-metadata-ingestion.md), [finite completion](43-source-completion-watermarks.md) and [forwarder](44-reviewed-forwarder.md) implement credential-owned fixture identity, indexed ACKs/dedup, historical snapshots, final synthetic watermarks and durable local retry/checkpoint/quarantine. Forwarder contact reports fixture capture as not applicable; missing measurements remain null. Current input is reviewed hand-authored metadata, not live/native capture. Live/PCAP registration and full lifecycle remain gated. Detection jobs are pending; worker/rule acceptance remains required.

MVP uses static origin IP-to-simulator mapping. IP is not durable hardware identity. DHCP/ARP and MAC history are P1. NAT, churn, spoofing, overlapping subnets and asymmetric routing can make mapping ambiguous; retain identity method/confidence and do not guess.

## Zeek versioning

Current implemented exercise: `python scripts/mg.py zeek-verify` (or `zeek-replay`) uses digest-pinned 9.0.1 on linux/amd64 and only its fixed header-only synthetic input. [Evidence](41-zeek-header-verification.md) records native output, analyzer controls, fresh-UID equivalence, CI command and limits. It accepts no external PCAP/interface argument and does not ingest events. Payload-sentinel authorization, runtime image hardening (MG-107) and live/PCAP source lifecycle remain open. Source registration is still fixture-only.

Pin exact release/container digest and keep source fixtures from that version. Treat log schema changes as compatibility changes. Run parser tests before upgrade. Use versioned Zeek docs. Zeek `uid` associates related Zeek logs; app idempotency still uses its own fingerprint scoped by sensor/source.

## Persisted source expiry

[Checkpoint117](117-source-expiry-machine-guards.md) and
[ADR-0045](adr/ADR-0045-source-retention-state.md) bound receipt lifetime: a
persisted tenant/source run returns fixed HTTP410 source_expired from the five
source-bound machine operations after current authentication and ownership.
Run state or a regressed clock cannot reactivate it. Before expiry, original
ACKs remain valid. Forwarder stops and preserves pending/checkpoint bytes without
quarantine or automatic re-registration. Explicit new simulation IDs remain
separate sources. This isolated guard adds no cleanup producer, public policy
switch or developer expiry; all read/worker consumers remain required.
