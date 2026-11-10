# ADR-0035: Workspace label settings and immutable boundary facts

- Status: Accepted and locally verified in checkpoint 60
- Date: 2026-11-10
- Issues: MG-094; extends ADR-0007/0011/0012/0034

Separate tenant presentation preferences from runtime/security configuration.
The initial editable allowlist is a display label with expected version. All
authenticated tenant roles may read this minimal workspace context and fixed
boundary facts; only current administrators may change it or use Settings UI.
Use GET `/api/v1/workspace/context` for this minimal projection, excluding
approval actor/time, origin and version. Full GET `/api/v1/settings` and PATCH
`/api/v1/settings` require current administrators.
Do not serialize runtime settings, credentials, arbitrary JSON configuration or
feature switches. Retained retention/AI/capture/enrichment work keeps its gates.

Use an additive tenant-owned override table with version, label, update actor
and server record time; actor has a composite tenant/user FK. Leave Tenant and
seed/provisioning identity unchanged. Before configuration, return inherited
registration label at version0, actor/time null. GET never persists. First real
change creates version1; actual changes increment, no-op keeps the version.
Typed discriminated provenance prevents invented approval/time. Concurrent
requests use current authorization/head ordering and expected-version conflicts.

Mutations append minimized settings audit metadata in the same transaction;
unknown responses require fresh owned review without automatic retry. UI
approval must bind current tenant/version/label and exact owned acknowledgement.
Display labels confer no authority; stable tenant identity remains credential-
derived. Read-only facts report current synthetic/fixture/AI-off/light/readiness
boundaries without implying clinical safety or implemented retention/deletion.

Migration creates only this table, preserving old models, schemas and history.
No backfilled user approval or implicit database reset is allowed. Settings UI
and its header consumer follow the verified API dependency. Future editable
settings require typed contracts, actual consumers, reviewed lifecycle and tests.
