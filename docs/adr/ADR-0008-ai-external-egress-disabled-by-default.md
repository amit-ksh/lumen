# ADR-0008: External AI Egress Disabled by Default

- Status: Accepted
- Date: 2026-11-04

## Decision

AI feature flag defaults off. Provider integration sends only bounded/minimized evidence and requires separate approval for data class and provider terms.

## Consequences

Core product works without external AI. No real environment data can be sent to an LLM accidentally through default configuration. Provider configuration and review are required before enablement.

## Current implementation guard (5 November 2026)

There is no reviewed provider adapter or accepted provider decision yet.
`AI_ENABLED=true` therefore fails configuration validation in every environment,
including development, demo and production. The default remains false. A flag
and an ambient `OPENAI_API_KEY` confer no enablement authority; the current
settings model has no provider-key field and no OpenAI SDK dependency.

Use an OpenAI key only when the user explicitly supplies it for MediGuard. Do
not read/reuse keys from the cable repository, another repository, global
environment, profiles or credential stores. A future provider adapter must
establish an explicit repository-specific credential source and satisfy the
existing data/provider/region/retention review before replacing this guard.
Optional AI remains a retained feature under MG-070–075, not a completed one.

## Requested Gemini configuration slot (12 November 2026)

Reserve an empty GEMINI_API_KEY in the example/new local bootstrap. Preserve an
existing repository-local entry without displaying or using its value. This
does not select or enable a provider, add a runtime key field, import an SDK or
authorize egress. Synthetic configuration tests cover both OPENAI_API_KEY and
GEMINI_API_KEY; neither grants enablement or appears in settings/health/OpenAPI.
The reviewed adapter, explicit repository credential source and data/provider/
region/retention gates above remain required.
