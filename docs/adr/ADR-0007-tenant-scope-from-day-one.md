# ADR-0007: Tenant Scoping from Day One

- Status: Accepted
- Date: 2026-11-04

## Decision

Include `tenant_id` on all tenant-owned records and enforce it in repository/service paths from initial migration, even though demo UX starts with one tenant.

## Consequences

Slightly more implementation discipline now, lower cross-tenant redesign risk later. Automated negative tests are mandatory; a column alone is insufficient.
