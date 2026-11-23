# ADR-0059: Regulatory documentation boundary

- Status: Proposed. Documentation only; no code or migration.
- Date: 2026-11-23
- Issues: MG-104; OD-005; OD-008
- Extends: ADR-0006
- Documents: [intended use](../c001-mg104-intended-use-draft.md), [questionnaire](../c002-mg104-impact-assessment-questionnaire.md), [device-side gates](../c003-mg104-conditional-device-side-gates.md)

> Not assessed. External gate open. This document makes no conformity, certification or regulatory classification claim.

## Decision

1. MG-104 is documentation only. It produces drafts and open questions, never a classification, conformity, certification, QMS or compliance statement.
2. Any conformity, jurisdictional or classification conclusion requires qualified external review (regulatory counsel, privacy counsel, an independent assessor as applicable). Self-assessment by the project or by an AI agent does not close the gate.
3. The intended-use draft describes a non-clinical, agentless, passive network-metadata monitoring and analyst-investigation tool. It is a statement of engineering intent, not a legal position, and does not assert the product is or is not a medical device.
4. Device-side, QNX agent, vendor integration or control-action work stays outside the MVP. It needs explicit user approval, a new ADR and safety/change-control review, per the gates in doc 167.
5. No UI, API, report or AI text may state or imply regulatory status, certification or clinical suitability.
6. India context (OD-008) is the only jurisdiction assumed for planning; every other jurisdiction is open.

## Consequences

- Traceability and backlog rows for MG-104 reference these documents and stay open.
- Risk R-034 tracks mistaken regulatory claims.
- Closing MG-104 requires dated written external review evidence, recorded by a superseding ADR.
- No product behavior changes.

## Alternatives rejected

- Self-declared classification: not defensible without qualified review.
- Starting QMS/IEC artifacts now: scope depends on unresolved intended-use and jurisdiction answers.
