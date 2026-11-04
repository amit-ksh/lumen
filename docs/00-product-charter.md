# 00 — Product Charter

## Product

**MediGuard** is a QNX-aware, agentless cybersecurity monitoring and investigation platform for healthcare/embedded-device network environments. Its MVP observes network metadata at a controlled sensor point, maps observed endpoints to a manually configured demo inventory, detects deviations from approved communication baselines and presents evidence for human investigation.

“QNX-aware” describes the intended target environment and device profiles. MVP does not inspect QNX internals and cannot prove a given endpoint is running QNX. A QNX host/VM may optionally generate traffic, but is not a prerequisite.

## Problem

Some healthcare/embedded devices cannot safely or practically accept additional endpoint software. Teams need a low-impact way to understand observed device communications, spot unexpected peers/services or repeated connection failures, and investigate without changing device software.

## Product promise

Help an analyst answer: which registered lab devices are represented at the monitored point; which peers/services are observed; which connections differ from baseline; what evidence caused an alert; how reliable is identity mapping; is sensor/coverage visibility incomplete; what should be checked next?

## Out of scope

No QNX agent, process telemetry, endpoint detection, clinical alarm monitoring, patient-care decision support, device control, active scanning, automatic containment, packet payload inspection, production hospital integration, patient-data processing, certification claim or promise of complete visibility.

## Users

- **Security analyst:** reviews alerts/evidence, records notes, changes incident status.
- **Security administrator:** manages devices, sensors, credentials, baselines, users and retention.
- **Read-only stakeholder:** views approved inventory, sensor status and incident summaries.

## MVP success criteria

1. Clean local setup from documented instructions.
2. Zeek processes synthetic PCAP or controlled lab capture into structured connection metadata.
3. Forwarder sends records to FastAPI with retries and idempotency.
4. Three seeded fictional device profiles appear in inventory.
5. At least three deterministic network rules create explainable alerts.
6. Analyst inspects evidence, adds a note and updates an incident.
7. UI distinguishes sensor health, observed coverage, identity confidence, severity and analyst status.
8. Tests prove deduplication, tenant isolation, authorization and detections.
9. Demo uses only synthetic data and states limitations clearly.

## Principles

Passive-first; evidence before interpretation; explicit uncertainty; human review; privacy by minimization; secure defaults; auditable changes; reproducible synthetic demos.
