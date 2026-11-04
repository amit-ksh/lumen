# ADR-0008: External AI Egress Disabled by Default

- Status: Accepted
- Date: 2026-11-04

## Decision

AI feature flag defaults off. Provider integration sends only bounded/minimized evidence and requires separate approval for data class and provider terms.

## Consequences

Core product works without external AI. No real environment data can be sent to an LLM accidentally through default configuration. Provider configuration and review are required before enablement.
