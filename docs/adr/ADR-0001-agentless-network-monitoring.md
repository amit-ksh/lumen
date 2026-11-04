# ADR-0001: Agentless Network Monitoring for MVP

- Status: Accepted
- Date: 2026-11-04

## Context

Device-side QNX telemetry creates authorization, manufacturer change-control, safety, compatibility, resource, signing and update concerns, and expands the trusted computing base.

## Decision

MVP is **agentless**. Observe network metadata using Zeek at an approved capture point or synthetic PCAP replay. Install no software on QNX devices.

## Consequences

Benefits: no device-image changes, device CPU/resource budgets, agent PKI/enrollment or native QNX compatibility blocker; reproducible demo. Costs: no process names/PIDs, filesystem/process events, device integrity measurements or direct endpoint state; visibility depends on capture topology; identity may be ambiguous due to DHCP/NAT/churn.

## Revisit when

A customer/manufacturer explicitly authorizes a device-side integration and separate safety/security/change-control plan exists. Do not reintroduce agent requirements implicitly.
