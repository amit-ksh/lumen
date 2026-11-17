# ADR-0042: Structured evidence-grounded assistance

- Status: Accepted local design and verified backend increment; external enablement unapproved
- Date: 2026-11-17
- Issues: MG-071/072/073; FR-021; NFR-003/004/010
- Extends: ADR-0005/0008/0040

## Decision

Use exact minimized BundleFacts and their canonical digest as the sole evidence
input. Accept structured scalar claims and original explanation references,
supported labelled hypotheses, missing-evidence codes and read-only checks.
Validate every entity/value/type/reference and complete selected-alert coverage
before rendering a factual summary and human-editable draft. Never display raw
model prose as validated evidence. Keep mandatory confidence/sampling/visibility
limits independent of model ordering. Invalid output falls back atomically to a
deterministic current-evidence explanation; invalid evidence fails closed.

Implement the user's preferred Gemini transport with explicit fictional test
credentials and the existing pinned httpx client, fixed HTTPS origin, bounded
streaming/deadline and no automatic retries, redirects, ambient discovery, tools
or provider SDK. The [design/plan](../106-evidence-grounded-assistance.md) defines
all contracts, limits, original-fact semantics and required negative evidence.

## Consequences and remaining approvals

This is not provider/model/region/retention, intended-use, key-source or live-call
approval. Existing Settings still rejects AI_ENABLED=true in every environment.
No stored key is read and no external model request is made during implementation.
No new API/UI, database, detector, human-status or device action is introduced.
Later MG-074 must prepare under current auth, release SQL locks during remote
work, then reauthorize and compare fresh evidence before showing a candidate.
Draft review/edit/save uses the ordinary human-authorized workflow.

MG-075 must resolve actual provider terms, data class, model/version/location,
retention/abuse handling and explicit repository credential source before egress.
The current provider terms require particular care for clinical/regulatory uses
and unpaid sensitive data; this ADR does not determine legal applicability or
approve a hospital deployment. Core detection remains independent of assistance.
