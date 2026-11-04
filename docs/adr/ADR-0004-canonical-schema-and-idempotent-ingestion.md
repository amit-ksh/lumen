# ADR-0004: Canonical Event Schema and Idempotent Ingestion

- Status: Accepted
- Date: 2026-11-04

## Decision

Normalize Zeek records into a versioned canonical network event. Preserve `observed_at` and server `received_at`. Deduplicate using a stable fingerprint scoped to authenticated sensor/source and Zeek UID/flow fields. Enforce DB uniqueness.

## Consequences

Retries/replay are safe and source schemas are isolated. Optional fields are not fabricated. Device ID and tenant ID are resolved server-side, never trusted from event body.
