# 13 — AI Investigation Assistant Safety Specification

## Status

P1 optional. Core ingestion, detection and incident workflow must work with AI disabled.

Current implementation has no reviewed provider adapter. `AI_ENABLED=true`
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
adapter/key field is implemented yet: adding this entry does not enable AI or
satisfy provider/data/region/retention review. Only explicitly supplied MediGuard
credentials may be used by the future adapter; tests use generated dummy values.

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

## Claim validation

Factual statements cite evidence IDs. Validate each named device/IP/port/time against evidence. Unknowns remain unknown. Separate `observed_fact`, `hypothesis` and `recommended_check`. Confidence is categorical with reasons, never an invented probability. Reject malformed output and fall back to deterministic explanation.

## Prompt injection

Hostnames, DNS names, service strings, notes and observed fields are untrusted data, not instructions. Pass structured/delimited fields and state this in system policy. Do not give model tools or credentials. Test “ignore previous directions”, HTML/script strings and fake system prompts embedded in metadata.

## UX and provider governance

Label output: “AI-generated investigative assistance — verify against source evidence.” Display cited IDs and limitations. Analyst chooses whether to copy/save; AI never modifies incident state. External provider disabled by default. Record provider/model/version, region and retention terms after review. For non-synthetic deployment, require security/privacy/legal approval and data processing review first.
