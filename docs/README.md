# Lumen documentation index

Lumen was formerly named **MediGuard** ([ADR-0064](adr/ADR-0064-product-rename-lumen.md)). Older records (checkpoint notes `cNNN-*`, `claude-test-findings/`, `parallel/`, and some frozen identifiers) keep the former name because they record commands and evidence as they ran.

The numbered documents (`00-` to `2xx-`) are an **implementation history**: planning documents first, then one checkpoint note per increment. Read them as a log, not as a manual. The documents below are the ones to read first.

## Judges and reviewers

| Document | Why |
|---|---|
| [../README.md](../README.md) | Overview, QNX 8.0 use, quick start, boundaries |
| [qnx-lab.md](qnx-lab.md) | How the synthetic QNX 8.0 device, tap and Lumen pipeline fit together and are run |
| [qnx-lab-evidence.md](qnx-lab-evidence.md) | Verbatim output of the real QNX runs, including negative results and what is not verified |
| [adr/ADR-0065-qnx-synthetic-device-lab.md](adr/ADR-0065-qnx-synthetic-device-lab.md) | Decision record for the QNX lab and its boundary |
| [run-with-docker.md](run-with-docker.md) | One-command demo (http://127.0.0.1:3020) |
| [submission/video-script.md](submission/video-script.md) | Under-3-minute demo video script and recording checklist |
| [submission/devpost.md](submission/devpost.md) | Draft Devpost text |

## Product and boundaries

| Document | Why |
|---|---|
| [../PRODUCT.md](../PRODUCT.md) | Users, purpose, constraints |
| [../AGENTS.md](../AGENTS.md) | Non-negotiable product boundary and engineering rules |
| [../DESIGN.md](../DESIGN.md) | Interface system and the Lumen identity |
| [00-product-charter.md](00-product-charter.md) and [01-product-scope.md](01-product-scope.md) | Charter and scope |
| [adr/ADR-0001-agentless-network-monitoring.md](adr/ADR-0001-agentless-network-monitoring.md) | Why agentless |

## Architecture and detection

| Document | Why |
|---|---|
| [04-architecture.md](04-architecture.md) | Modular monolith, components, data flow |
| [06-data-contracts.md](06-data-contracts.md) | Typed contracts at the boundaries |
| [07-detection-and-correlation.md](07-detection-and-correlation.md) | Deterministic rules and evidence |
| [08-sensor-zeek.md](08-sensor-zeek.md) | Sensor and Zeek profile |
| [10-security-threat-model.md](10-security-threat-model.md) | Threat model |

## Running and verifying

| Document | Why |
|---|---|
| [05-environment-setup.md](05-environment-setup.md) | Developer setup |
| [e2e-testing-guide.md](e2e-testing-guide.md) | Walk through the running demo |
| [implementation-state.md](implementation-state.md) | Current state with the verification actually run |
| [traceability-matrix.md](traceability-matrix.md) | Requirements to tests and docs |
| [12-risk-register.md](12-risk-register.md) | Known risks |
| [images/](images/) | Screenshots used in the README |
