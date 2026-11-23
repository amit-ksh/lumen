# 166 — MG-104 Impact Assessment Questionnaire

> Not assessed. External gate open. This document makes no conformity, certification or regulatory classification claim.

All items are OPEN. A qualified reviewer must answer them; nothing here is answered or implied by the project. Context: [intended use](c001-mg104-intended-use-draft.md), [ADR-0059](adr/ADR-0059-regulatory-documentation-boundary.md), [doc 14](14-compliance-and-standards.md).

## A. Jurisdiction (OD-008)

- A1 OPEN. India context is the planning assumption only. Which Indian regulators and instruments apply to a monitoring product of this kind, if any?
- A2 OPEN. Which other jurisdictions (EU, US, UK, others) are in scope for any customer or pilot?
- A3 OPEN. What are the legal roles (manufacturer, vendor, operator, processor) in each jurisdiction?
- A4 OPEN. Does pilot use differ from commercial use for applicability?

## B. Software as a medical device

- B1 OPEN. Does the intended-use draft fall outside medical device definitions in each jurisdiction?
- B2 OPEN. Does monitoring network behavior of medical devices change the answer, given no clinical function?
- B3 OPEN. Could any current or planned wording be read as a clinical or safety claim?
- B4 OPEN. Which marketing, UI or report claims must be prohibited or reviewed?
- B5 OPEN. Would future device-side or control features change classification? See [doc 167](c003-mg104-conditional-device-side-gates.md).

## C. Data protection

- C1 OPEN. Which privacy laws apply to network metadata (IPs, MACs, hostnames, DNS names) that may identify people or devices?
- C2 OPEN. Is metadata from a real hospital network personal or sensitive data in each jurisdiction?
- C3 OPEN. What lawful basis, notice, residency and retention limits apply to a real-data pilot?
- C4 OPEN. What breach notification and processor obligations would apply?
- C5 OPEN. Is the engineering retention range (1..3650 days) acceptable? It is not a legal claim.
- C6 OPEN. What conditions apply if external AI is ever enabled (it is disabled by default)?

## D. Cybersecurity premarket expectations

- D1 OPEN. Do any jurisdictions expect premarket cybersecurity documentation for this product category?
- D2 OPEN. Are an SBOM, threat model and vulnerability-handling policy expected, and in what form?
- D3 OPEN. What coordinated disclosure and patching commitments are expected?
- D4 OPEN. What do customer procurement or hospital security reviews require?

## E. QMS and standards applicability

- E1 OPEN. Is a QMS (for example ISO 13485) required, or only an information-security management system?
- E2 OPEN. Does IEC 62304 apply to this software, and at what safety class if so?
- E3 OPEN. Does ISO 14971 risk management apply, or is the existing risk register sufficient for non-clinical scope?
- E4 OPEN. Does IEC 81001-5-1 apply to the development lifecycle?
- E5 OPEN. Which other standards (IEC 62443, ISO 27001, others) are customer-driven?
- E6 OPEN. What evidence would an independent assessor need beyond current traceability?

## F. Reviewer record

| Field | Value |
|---|---|
| Reviewer and qualification | Not recorded |
| Date | Not recorded |
| Outcome | Not assessed |
| Evidence link | None |
