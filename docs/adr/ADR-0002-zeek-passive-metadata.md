# ADR-0002: Zeek as Primary Passive Network Metadata Engine

- Status: Accepted
- Date: 2026-11-04

## Context

Building packet parsing/protocol handling inside the application adds unnecessary complexity. MVP needs structured connection metadata and repeatable scenarios, not a full IDS signature catalogue.

## Decision

Use a pinned Zeek release for passive metadata. Enable JSON `conn.log` for MVP. Do not write custom packet parser or require Suricata.

## Consequences

The app depends on Zeek schema compatibility and a known capture point. Zeek output is not a guarantee traffic is malicious or safe. DNS logs are deferred. PCAP replay is default for local/CI; live capture is optional on Linux.

## Revisit when

A verified requirement needs signature-based IDS or another source; consider Suricata as a separate adapter rather than replacing canonical events.
