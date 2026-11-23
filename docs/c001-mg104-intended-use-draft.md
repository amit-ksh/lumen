# 165 — MG-104 Intended-use Draft

> Not assessed. External gate open. This document makes no conformity, certification or regulatory classification claim.

Draft for qualified review. It records engineering intent only. See [ADR-0059](adr/ADR-0059-regulatory-documentation-boundary.md), [compliance doc 14](14-compliance-and-standards.md) and [scope](01-product-scope.md).

## 1. Intended-use statement (draft)

MediGuard is a non-clinical cybersecurity monitoring prototype. It passively analyzes network metadata (Zeek-derived connection records) from synthetic lab traffic and presents deterministic, explainable investigative signals to a security analyst.

## 2. Intended users and environment

- Security or biomedical-engineering analysts reviewing alerts.
- Synthetic lab environment only. No real patient traffic, PHI or production captures.
- Agentless: no software on, or change to, monitored devices.

## 3. Indications (what it is for)

- Show observed network-level behavior of devices and identity confidence.
- Raise investigative signals from versioned deterministic rules.
- Show telemetry gaps (missing visibility) as gaps, not as compromise.
- Support manual, analyst-owned investigation records.

## 4. Explicit exclusions

MediGuard does not and must not:

- diagnose, treat, prevent or monitor any disease or physiological state;
- generate clinical alarms or inform clinical decisions;
- control, block, isolate, reboot or configure any device (no remote control or enforcement);
- claim process, PID, executable, filesystem, syscall or device-internal telemetry;
- inspect, store or forward packet payloads;
- confirm compromise (alerts are signals, not findings);
- advise disconnecting, disabling, replacing or removing a medical device from clinical service;
- use an LLM to detect, change severity, suppress, close or act;
- run a QNX agent or require target image changes.

## 5. Claims policy

- Do not claim compliance, certification, clearance or classification.
- Do not describe the product as safe for clinical use.
- Alert wording stays investigative; silence is a telemetry gap.

## 6. Open points for the reviewer

- Does this statement stay non-clinical given the intended customers and claims? See [doc 166](c002-mg104-impact-assessment-questionnaire.md).
- Which claims would change the answer? Any change to Section 4 needs a new ADR and review.
- A real-data pilot is blocked until OD-008 and the questionnaire are answered externally.

## 7. Status

Not assessed. External gate open. No reviewer, date or outcome is recorded.
