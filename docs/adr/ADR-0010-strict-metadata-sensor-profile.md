# ADR-0010: Strict metadata collection profile

- Status: Accepted boundary interpretation; Zeek runtime verification pending
- Date: 2026-11-05
- Extends: ADR-0001, ADR-0002, ADR-0006

## Context

Forwarding only conn.log does not prove Zeek avoided application payload analysis. Zeek's default protocol analyzers can inspect application bytes to identify services and emit other logs. AGENTS.md prohibits payload inspection as well as storage/forwarding. Earlier docs did not distinguish these facts.

## Decision

Use an explicitly minimal L3/L4 connection-metadata Zeek profile with application protocol analyzers, file extraction, DNS/HTTP/TLS content logs and payload persistence disabled. Review analyzer loading, not just log filters. Capture/replay only reviewed synthetic inputs. The API and forwarder accept an allowlisted metadata schema and never packet bytes or arbitrary original rows. `service` is nullable; port numbers never prove application service identity. NET-002's existing port/transport predicate remains fully implementable.

Do not enable a live profile until the exact Zeek build demonstrates this property with synthetic sentinels and analyzer/log inventory tests. Fixture-mode integration can proceed, explicitly labelled as hand-authored synthetic Zeek-shaped metadata. A synthetic header-only PCAP is test input, not application event storage. No PCAP upload/retention endpoint is added. L3/L4 packet handling by the sensor is distinct from inspecting application payload; validation must prove analyzers do not cross that boundary.

## Preserved future scope

DNS/SNI and richer service attribution remain in P1 planning. They require a proposed boundary-changing ADR and explicit authorization before any application payload analysis. Disabling dns.log alone is insufficient. Device-side integrations, production data and active control retain their existing gates. The user's request to preserve features is not interpreted as approval to override AGENTS.md boundaries.

## Verification

Pin Zeek image digest and record `zeek --version`; inspect loaded analyzers; replay synthetic payload sentinels; assert only permitted connection fields/output exist and payload analyzers are disabled. Missing proof blocks live sensor readiness. Test that fixture, logs, DLQ, HTTP errors and AI requests contain no raw input/payload. Record the connection-end logging delay separately from post-commit detection latency.
