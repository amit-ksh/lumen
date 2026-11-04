# ADR-0006: Synthetic Data and Non-Clinical Product Boundary

- Status: Accepted
- Date: 2026-11-04

## Decision

MVP fixtures/demos use fictional device profiles and benign synthetic traffic. MediGuard is presented as a non-clinical cybersecurity monitoring/analytics prototype; it does not perform clinical monitoring, diagnosis, treatment, alarm delivery or device control.

## Consequences

Demo must visibly state data/scope limitations. Network metadata may be sensitive in real deployments; “no PHI” applies only to controlled synthetic fixtures. Regulatory classification remains a counsel-led question if intended use/claims change.
