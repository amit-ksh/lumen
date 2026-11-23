# 167 — MG-104 Conditional Device-side Gates

> Not assessed. External gate open. This document makes no conformity, certification or regulatory classification claim.

Applies only to a future optional QNX lab (OD-005) or device-side/vendor work. Nothing here is approved or scheduled. Context: [ADR-0059](adr/ADR-0059-regulatory-documentation-boundary.md), [scope](01-product-scope.md), [roadmap](28-implementation-roadmap.md).

## 1. Baseline

The MVP is agentless and network-only. A QNX VM/device is an optional traffic source, never a prerequisite. The fixture path exercises the app with no QNX hardware.

## 2. Gates before any QNX lab traffic

- G1 Written user approval naming the lab and scope.
- G2 Synthetic data only; no PHI, patient traffic or customer captures.
- G3 Target image preserved: no agent, no config change, no installed software.
- G4 Capture is passive, scoped and recorded (interface, window, owner).
- G5 Observable network metadata verified before any claim about the source.
- G6 Lab isolated from clinical networks.

## 3. Gates before any device-side work

Each item must be met and recorded. Any miss blocks the work.

- D1 Explicit new user approval for the specific change.
- D2 New ADR superseding the agentless boundary for that scope.
- D3 Safety and change-control review by qualified people.
- D4 Qualified regulatory review of the changed intended use ([doc 166](c002-mg104-impact-assessment-questionnaire.md)).
- D5 Vendor/owner written authorization where a third-party device or software is involved.
- D6 Threat model and rollback plan for the device-side component.
- D7 Test evidence on non-clinical lab hardware only.
- D8 Updated risk register, traceability and intended-use draft.

## 4. Permanent prohibitions (not gate-able here)

- No remote control, enforcement, blocking, isolation or reboot.
- No automated clinical workflow actions.
- No process, PID, path, filesystem, syscall or device-internal telemetry claims without D1-D8.
- No guidance to disconnect or remove a device from clinical service.

## 5. Status

Not assessed. External gate open. All gates are unmet and unscheduled.
