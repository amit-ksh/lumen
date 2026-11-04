# ADR-0005: Deterministic Detection Before AI

- Status: Accepted
- Date: 2026-11-04

## Decision

Rules are deterministic, versioned and testable. Severity is assigned by rule. Evidence confidence and identity confidence are separate categorical fields. AI is optional and only summarizes/hypothesizes from a curated evidence bundle.

## Consequences

MVP is testable without an LLM; provider failure does not affect detection. Unsupported claims are rejected; AI never changes alert state, severity or configuration.
