# 25 — Implementation Checklists

## API module

- [ ] Pydantic schemas with bounds.
- [ ] Tenant derived from authenticated context.
- [ ] Role authorization at service/API boundary.
- [ ] Tenant-scoped parameterized repository methods.
- [ ] State transitions validated.
- [ ] Sensitive mutation audited.
- [ ] Unit, integration, authorization and failure tests.
- [ ] OpenAPI docs and traceability updated.

## Database change

- [ ] Alembic migration created.
- [ ] Foreign keys, unique constraints and indexes reviewed.
- [ ] `tenant_id` and delete semantics reviewed.
- [ ] Data migration/rollback considered.
- [ ] Upgrade tested from empty and prior schema.
- [ ] Sensitive fields classified and retention defined.
- [ ] Audit requirements implemented.

## Frontend feature

Build/prototype generation must finish before native application tests in the
same checkout. Next cleans .next, which contains the current .next/e2e test
output; concurrent execution invalidates browser acceptance. See [checkpoint98](98-private-saved-filter-ui.md).

- [ ] Loading, empty, stale, error and unauthorized states.
- [ ] Keyboard and screen-reader labels.
- [ ] Server-side authorization remains authoritative.
- [ ] Observed network strings safely escaped.
- [ ] No “all devices secure/healthy” implication.
- [ ] Severity/confidence/identity confidence distinguished.
- [ ] Responsive layout/table overflow reviewed.
- [ ] Shared design tokens/components reused.

## Detection rule

- [ ] Rule ID/version and exact predicate.
- [ ] Source fields and evidence references.
- [ ] Severity rationale and identity requirement.
- [ ] False-positive/negative notes.
- [ ] Positive, negative and boundary tests.
- [ ] Duplicate and out-of-order tests.
- [ ] No process-level or malicious-intent overclaim.

## Release

- [ ] P0 requirements pass; CI green.
- [ ] Security scan reviewed; SBOM generated.
- [ ] Migrations validated.
- [ ] Synthetic data only.
- [ ] Known limitations visible.
- [ ] Rollback/support notes exist.
