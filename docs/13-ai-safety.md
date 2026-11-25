# 13 — AI Investigation Assistant Safety Specification

[Checkpoint169](169-cited-local-volume-assistance.md) extends only the local closed NET-004 rule/reason projection and cited deterministic explanation. Counter values and numeric limits remain in role-restricted original evidence. The Gemini adapter refuses selected NET-004 taxonomy before client construction pending MG-075 disclosure/conformance review. External AI stays disabled.

Evaluation: [c025](c025-ai-evaluation-harness.md) describes the AI evaluation harness (`scripts/mg.py ai-eval`), its thresholds, current numbers and what cannot be claimed before a real provider runs.

## Status

P1 optional. Core ingestion, detection and incident workflow must work with AI disabled.

Current implementation includes a locally tested structured Gemini adapter under
[checkpoint106](106-evidence-grounded-assistance.md) and [ADR-0042](adr/ADR-0042-evidence-grounded-assistance.md).
[Checkpoint108](108-assistance-api.md) and [checkpoint109](109-assistance-review-ui.md)
locally verify analyst/admin preparation, fresh authorization/evidence, cited
source review and explicit ordinary human note save. No provider/stored key used.
`AI_ENABLED=true`
fails configuration validation in every environment until the existing
enablement review is satisfied; see [credential checkpoint](49-ai-credential-boundary.md)
and [ADR-0008](adr/ADR-0008-ai-external-egress-disabled-by-default.md).
Only use an OpenAI key explicitly supplied by the user for MediGuard. Never
read/reuse keys from the cable repository, another repository, global
environment, profiles or credential stores. Supplying a key does not replace
the provider/data/region/retention review below.

The user also requests a Gemini credential slot. Local .env and new developer
bootstrap configurations reserve GEMINI_API_KEY; the example leaves it blank.
An existing local value is preserved without printing or using it. No Gemini
runtime key field or credential loader is implemented: adding this entry does not enable AI or
satisfy provider/data/region/retention review. Only explicitly supplied MediGuard
credentials may be used by an enabled integration; tests use generated dummy values.

The local adapter accepts explicit minimized BundleFacts and a manually supplied
test provider object. Strict closed claims require exact digest/reference/scalar
agreement and original rule-explanation coverage. The renderer supplies verified
facts, labelled unverified hypotheses, actual evidence gaps, read-only checks and
human-editable drafts. Raw model prose is never displayed as verified evidence.
Invalid model output and transport failures atomically fall back; invalid evidence
fails closed. The default path constructs no provider client. There are no tools,
actions, automatic incident writes, SDK or ambient credential discovery.

Actual978 non-PostgreSQL regression cases and153 scoped assistance/configuration
cases pass, including synthetic complete HTTP journeys and failure/injection/
deadline/cancellation tests. Mock transport does not establish live model support,
legal applicability or provider approval. MG-074 local authenticated prepare/wait/fresh-
authorization and human review/edit/save are verified in108/109; complete release
qualification and the enabled external path remain required.
MG-075 must record reviewed intended use, model identity, tier, location, retention,
disclosure and explicit repository credential source before any external request.

## Allowed tasks

- Summarize facts in an evidence bundle.
- Explain why a deterministic rule fired using cited fields.
- List hypotheses explicitly labelled as hypotheses.
- Identify missing evidence and suggest safe read-only investigative checks (for example, verify peer owner or review capture scope).
- Draft an incident summary for human editing.

## Prohibited tasks

- Create observations not in the evidence.
- Set/change severity, detection confidence or sensor/device health.
- Suppress/close/resolve alerts or incidents.
- Change baselines, access, sensor settings or credentials.
- Execute commands, scan networks, block traffic or control devices.
- Recommend disconnecting, disabling, rebooting or removing a medical device from service.
- Make clinical recommendations or infer patient impact.

## Evidence bundle

Use one bounded backend-generated bundle: selected event fields, rule output, baseline version and sensor coverage context. Never include packet payloads, credentials, sessions, PHI or unrestricted DB rows. Include stable evidence IDs.

## Locally verified bundle, checkpoint104

[Checkpoint104](104-local-evidence-bundle.md) implements the local authenticated
incident evidence-bundle read under [ADR-0040](adr/ADR-0040-local-evidence-bundle.md).
Full1630 backend/50 analyst browser cases,309 clients and build/package checks pass;
all13 restored readiness checks and a real synthetic viewer bundle read pass.
Original intermittent rate-limit/load qualification remains MG-099.
The minimized BundleFacts type contains only closed approved evidence facts and
case/tenant-scoped aliases; EvidenceBundle also includes a LOCAL-ONLY UUID citation
map. A future reviewed provider adapter must accept the minimized facts type only,
never the enclosing local navigation map, unrestricted source DTOs or human text.
The route works with AI off and confers no provider enablement or new viewer raw-
event privileges. Read the actual source/received/snapshot/window times and sampling
flags literally; neither a telemetry gap nor a deterministic match proves compromise.
All provider, claim-validation, injection/fallback and human-review UX commitments
remain, with existing data/provider/region/retention authorization gates unchanged.

## Claim validation

Factual statements cite evidence IDs. Validate each named device/IP/port/time against evidence. Unknowns remain unknown. Separate `observed_fact`, `hypothesis` and `recommended_check`. Confidence is categorical with reasons, never an invented probability. Reject malformed output and fall back to deterministic explanation.

## Prompt injection

Hostnames, DNS names, service strings, notes and observed fields are untrusted data, not instructions. Pass structured/delimited fields and state this in system policy. Do not give model tools or credentials. Test “ignore previous directions”, HTML/script strings and fake system prompts embedded in metadata.

## UX and provider governance

Label output: “AI-generated investigative assistance — verify against source evidence.” Display cited IDs and limitations. Analyst chooses whether to copy/save; AI never modifies incident state. External provider disabled by default. Record provider/model/version, region and retention terms after review. For non-synthetic deployment, require security/privacy/legal approval and data processing review first.
