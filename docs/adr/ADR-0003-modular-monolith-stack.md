# ADR-0003: FastAPI Modular Monolith, Next.js and PostgreSQL

- Status: Accepted
- Date: 2026-11-04

## Decision

Use FastAPI + Pydantic + SQLAlchemy + Alembic + PostgreSQL for API/persistence; Next.js App Router + TypeScript + pnpm + TanStack Query for web; Python forwarder and simulator. Keep API as modular monolith.

## Rationale

Typed HTTP contracts, relational evidence/audit relationships and familiar web stack meet MVP needs. Premature microservices add deployment complexity without evidence.

## Consequences

Run web/API/forwarder/Zeek as separate processes as needed, but keep domain services in one API codebase. Extract only when scaling/ownership evidence supports it. Preserve existing repo conventions if already functional unless a new ADR justifies migration.
