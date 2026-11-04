# 01 — Product Scope and Feature Definition

## MVP boundary

The MVP proves the complete path from a Zeek connection record to a deterministic alert, analyst investigation and auditable disposition.

### P0 — Required

| Capability | Included | Excluded |
|---|---|---|
| Device inventory | Seed/manage fictional profiles; static IP mapping | CMMS/NAC asset discovery |
| Sensor registry | Create sensor, issue/revoke token, heartbeat | Hospital PKI or device-agent enrollment |
| Zeek ingestion | `conn.log` JSON, validate, normalize, idempotent batches | Custom DPI parser, payload processing |
| Canonical event store | Flow metadata, times, source, mapping method/confidence | Raw packet/PCAP retention |
| Baseline | Approved peer IP and destination port/service per demo device | ML auto-learning, automatic baseline change |
| Detections | New peer, unexpected port/service, repeated failures, sensor heartbeat gap | Process/network correlation, definitive compromise verdict |
| Incident workflow | Evidence, timeline, notes, open/under-review/resolved | Automated remediation or clinical action |
| Dashboard | Inventory, alerts, incidents, sensor health/coverage | Claim of complete visibility/device health |
| Access | Analyst auth; admin/analyst/viewer roles | Enterprise SSO |
| Audit | Append-only application records + hash-chain verification | WORM/tamper-proof guarantee |
| Simulator | Benign synthetic scenarios | Clinical-grade device emulation |

### P1 — After P0 is stable

- Optional AI investigation summary from curated evidence bundle.
- DNS metadata after privacy review; SNI only when actually observable.
- DHCP/ARP identity enrichment.
- CSV export, saved filters, richer incident notes.
- OCSF/ECS adapter and SIEM export.
- Additional scenarios and resilience/load tests.

### P2 — Production/later

- Managed multi-tenant onboarding UX.
- CMMS/biomedical inventory, NAC, DNS/DHCP, LLDP and SIEM integrations.
- Customer-managed Linux sensor appliance, HA and fleet management.
- Hospital PKI/mTLS, managed secrets and SSO/MFA.
- WORM/external audit anchoring, formal incident response and disaster recovery.
- Regulatory impact assessment, formal QMS and independent conformity evaluation where required.
- Device-side QNX/vendor integration only if separately authorized and justified.

## Synthetic device profiles

Use fictional patient monitor, infusion pump and ventilator profiles only as network-behaviour examples. They are not clinical emulators and must not be represented as validating clinical behaviour.

## Detection semantics

A rule match is an alert signal, not proof of attack. `severity` is assigned by deterministic rule. `confidence` describes evidence strength, not a probability. `identity_confidence` describes asset mapping quality. Sensor silence is a visibility issue, not device compromise.

## UI language

Prefer “Unapproved peer observed”, “Unexpected service observed”, “Repeated connection failures”, “Sensor heartbeat overdue”, “Visibility incomplete”. Avoid “Device hacked”, “Patient at risk”, “Safe device”, “Compromised QNX process”, “Device healthy” and “Disconnect the device”.

## Demo assumptions

One tenant (but `tenant_id` in all tenant-owned records); static demo IP mapping; one Zeek sensor or PCAP replay source; synthetic traffic only; local/isolated deployment, no production hospital network.
