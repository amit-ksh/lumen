# ADR-0013: Inventory and historical static identity

- Status: Accepted; current server implementation and [local evidence](../34-inventory-and-static-identity.md); UI/ingestion/deployment integration pending
- Date: 2026-11-05
- Issues: MG-022/023/094; FR-001/008/018/019; extends ADR-0007/0009/0012

## Decision

Inventory is tenant-owned fictional network-behavior metadata. Devices have a stable asset tag, editable name/profile/description, optimistic version and a one-way administrative archive time/reason. Profiles include the three supplied fictional monitor/pump/ventilator examples and `other`; no clinical behavior, internal telemetry or device control is implied. Archive preserves rows/references and prevents further changes/new mappings. There is no destructive delete or restore endpoint. Capture segments have immutable slug/name/scope documentation; a scope label is not measured coverage.

A mapping has a stable tenant/device/capture-segment binding. Its immutable revisions contain address, categorical identity confidence, active/retired state, rationale, author, publication time and half-open UTC effective interval. Publication requires a current mapping version. A new effective start cannot precede server time. Future scheduling and cancellation are allowed: a higher version starting now supersedes an older future schedule once its own start is reached. Revisions can share an effective start; their unique, increasing version resolves publication order. Changing a mapping's device or segment requires another mapping and retirement of the old one. Ordinary HTTP requests cannot backdate. Controlled synthetic seed/test provisioning uses its explicit synthetic clock, not a browser override.

At source event time, select the highest version of each mapping whose start is <= that time, then apply its active state, optional exclusive end, address, tenant and capture segment. Never filter by address/end/state before selecting that revision: doing so could resurrect a superseded mapping. A later version's exclusive end never revives older revisions. Zero matches are unknown; multiple matches, even for the same device, are ambiguous. One match yields static identity with its configured confidence and exact revision reference. Preserve candidate revision IDs separately; return at most 100 candidates with explicit truncation/count lower bound. NET rules later require the ADR-0009 unambiguous/high identity policy.

Device archive excludes identity only at/after its immutable archive time. Historical resolution before archive still uses the old revisions, and previously stored event references never change. Scheduled mapping revisions remain historical rows but cannot reactivate an archived device. All interval inputs require timezone-aware UTC-normalized times and valid host IP addresses (no prefixes or IPv6 zone identifiers). Mapping intervals never imply hardware identity or a clinical state.

## API, constraints and transactions

All current roles can read inventory, segment documentation and mapping history. Only admin can create/edit/archive devices, create segments or publish/retire mappings. Reuse session/CSRF/Origin and committed admin mutation budgets from ADR-0012. IDs/cursors/body labels never select tenant authority. Pages cap at 100; mapping resolution is internal and receives trusted tenant/segment/time, not an unauthenticated endpoint.

Use additive Alembic migration, composite tenant FKs for mapping device/segment, revision mapping and author, explicit scoped SQL and RESTRICT deletes. Store PostgreSQL INET host addresses; constrain profile/confidence/state, version, text bounds and interval ordering. Domain changes and minimized audit append commit together; preserve the existing tenant-head lock order. Rationale remains bounded domain data, not copied into logs or audit details. Changes do not generate alerts or rewrite events; ingestion/detection integrates the exact revision reference later.

Required evidence: empty/prior migration/drift and preserved audit history; all roles, every resource read/write, wrong-tenant and foreign-parent negatives; CSRF/Origin; invalid IP/time/profile/version; source-time boundaries, supersession without resurrection, unknown/ambiguous/multiple segments/tenants, scheduling/retirement/archive/history; concurrent updates; domain/audit rollback and API commit failure. UI, seed/sensors and persisted event attribution remain later evidence gates. This decision adds no capture, enrichment, external egress or device action.
