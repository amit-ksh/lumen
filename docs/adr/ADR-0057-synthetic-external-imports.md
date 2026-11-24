# ADR-0057 - Synthetic CMMS, NAC and LLDP file imports (local lab only; external gate open)

- Status - Accepted for F11 local implementation ([checkpoint c015](../c015-external-imports.md)). Builds on the hardware bindings of [ADR-0048](ADR-0048-synthetic-passive-identity.md). The external gate (vendor APIs, customer contracts, real data) stays open.
- Date - 2026-11-24.
- Backlog - MG-085, MG-100 (the synthetic file-import slice only).

## Context

Enterprise adapters for a maintenance system (CMMS), network access control (NAC) and LLDP would add asset context and hardware-address hints. MediGuard is agentless and passive, uses synthetic lab data only, and must not open outbound connections, ingest person or patient data, or let an external source change how identity is resolved. A contract and security review is required before any real adapter.

## Decision

1. **Files only.** An administrator uploads a versioned CSV or JSON file. There is no vendor API, no scheduler and no outbound connection. The contract version is 1; three kinds are defined and every contract is closed (an unknown column or key refuses the whole file):
   - `cmms_assets`: `asset_tag`, `model`, `location_label`.
   - `nac_endpoints`: `mac` (synthetic `02:` prefix only, normalized as in ADR-0048), `ip`, `segment` (capture segment slug), `posture` (label).
   - `lldp_neighbors`: `asset_tag`, `neighbor_chassis` (a `02:` MAC or `lab-` identifier), `neighbor_port`.
   A short list of person-like column names (patient, mrn, name, owner, email and similar) gets a specific refusal. Text cells are printable ASCII, at most 64 characters. A file is limited to 200,000 characters and 500 rows; the transport limit is 262,144 bytes.
2. **Whole-file validation.** The first bad row refuses the file; nothing is partially accepted and errors never echo content. Duplicate natural keys in one file are refused.
3. **Dry run, then apply.** `POST /api/v1/imports` validates and stores a `previewed` batch with a computed diff against current state (new, changed, unchanged, not matched, binding suggestions) and applies nothing. `POST /api/v1/imports/{id}/apply` recomputes the diff and writes. Both are administrator-only with CSRF, rate-limited and audited (`import.previewed`, `import.applied`).
4. **Idempotency.** The batch digest is the SHA-256 of the validated rows with kind and version (format and row order do not matter). `(tenant_id, kind, digest)` is unique: a repeat upload returns the existing batch (`duplicate: true`), and a repeat apply writes nothing and audits nothing.
5. **Attributes are descriptive.** `external_asset_attributes` rows are effective-dated (a changed value closes the open row and opens a new one), carry their source (`cmms`, `nac`, `lldp`) and a confidence (`medium` for CMMS and LLDP, `low` for NAC posture). CMMS and LLDP rows match devices by asset tag; NAC rows match by segment slug and the existing static mapping of the address. Unmatched, archived or conflicting rows are reported and skipped. Attributes are shown on device detail and never read by the resolver, rules or alerts.
6. **NAC creates suggestions only.** An applied NAC row may create a pending `binding_suggestions` row for a device that already has a static mapping at that address on that segment. A suggestion has no effect on the identity resolver, ingestion or any rule. An administrator approves or rejects each one with a rationale; approval calls the same `create_binding` path as a hand-made binding (same checks, binding start at approval time, no backdating, `binding.created` audit) and a repeat or conflicting decision is refused. A MAC that is already bound, or already has a pending suggestion, is not suggested again.
7. **Output neutralization.** Cell values are stored and returned literally and rendered as text. The one export (`GET /api/v1/imports/{id}/export`) reuses the metadata-export CSV writer, which prefixes every cell with an apostrophe, so no exported cell begins with a formula character.
8. **Retention.** `retention_policy_revisions.external_import_days` (1 to 3650 or unset) is stored and audited at policy level, like the first form of `passive_identity_days`. Expiry of imported rows is not built. Meanwhile attributes and suggestions pin their device in the identity retention review (`external_import`), so an archived device cannot be erased under them. Downgrade of 0047 refuses while any batch, attribute, suggestion or period exists.
9. **Tenant scoping.** Every query and write carries `tenant_id`; composite foreign keys tie attributes, suggestions and batches to the same tenant's devices, segments, users and bindings. The digest is unique per tenant, so another tenant uploading the same bytes gets its own batch.

## Boundaries kept

Agentless and passive; no QNX agent; no process, filesystem or device-internal claims. Synthetic values only (`02:` MACs, reviewed shapes, no person or patient field). No payload. No remote control, enforcement or isolation. Imported context never changes alert severity, evidence confidence or identity confidence, and an alert is still an investigative signal. No copy advises changing a device's clinical service.

## Gated (external gate open)

Vendor APIs and credentials, customer contracts and data-sharing agreements, real asset or NAC exports, scheduled or continuous sync, mapping of customer identifiers, and a contract and security review. Nothing here claims interoperability with any named product.

## Consequences and limits

- Imported attribute expiry and receipts in the signed recovery record are not built (retention period is stored only).
- NAC suggestions require an existing static mapping; devices without one are reported as not matched.
- Attribute history is kept; there is no delete or edit of an applied batch.
