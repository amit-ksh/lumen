# ADR-0041: Versioned local network metadata adapters

- Status: Accepted local mapping; primary functional/package verification recorded, delivery/release gates remain
- Date: 2026-11-17
- Issues: MG-083; FR-007/019/020; NFR-003/004/006/010
- Extends: ADR-0004/0009/0010/0021/0027

## Decision

Adopt independent decision MG-083-D1 and its exact documented
[mapping and precision limits](../parallel/mg-083-adapter.md). Use one pure,
bounded deterministic module to convert the existing typed canonical event and
trusted server-side source context to pinned OCSF1.6.0 or ECS9.2.0 JSON bytes.
Keep original facts in the documented closed retained namespace. Validate supported
standard fields against the bundled, hash-pinned unmodified upstream artifacts.

The current reviewed input boundary is fixture-mode synthetic metadata without
observed application service. Preserve unsupported canonical values as documented;
never promote ICMP pseudo-ports or broad labels to unsupported endpoint/IANA facts.
Do not infer severity, finding confidence, direction, application or compromise.

## Consequences

No database, new API, destination configuration, batch delivery, network access,
provider, collection or device-side action. The caller must perform existing
tenant/sensor authorization and selection before constructing SourceContext.
The local adapter does not establish permission to disclose sensitive metadata.
MG-084 delivery and destination authorization remain required.

The schema validator is test-only in the existing dev group, with unchanged
production dependencies and existing package identities. It is not a runtime
download/validation service. Pinning and tests prove the documented mapping of
supported fields, not certification, complete standards coverage or destination
acceptance. [Checkpoint105](../105-ocsf-ecs-integration.md) records actual primary
integration evidence, all remaining gates and rollback scope.
