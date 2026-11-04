---
name: mediguard-database-auth
description: "Implement MediGuard PostgreSQL models/migrations, tenant repositories, role/session authorization and transactional audit integrity."
---

# Mediguard Database Auth

Read [AGENTS.md](../../../AGENTS.md) first. Use the repository's existing product boundaries and [execution ledger](../../../docs/implementation-state.md). Inspect Git/user work before editing. Read only the linked documents relevant to this task. Preserve the full [feature ledger](../../../docs/28-implementation-roadmap.md); completion needs observed evidence. Record actual commands/results and next issue IDs; commit each completed checkpoint as requested by the user. Existing authorization covers routine implementation, not boundary changes or external publication.

Read [architecture](../../../docs/04-architecture.md), [data contracts](../../../docs/06-data-contracts.md), threat model, ADR-0007/0009 and [ADR-0011](../../../docs/adr/ADR-0011-development-and-session-topology.md). Use Alembic and PostgreSQL for schema/locking evidence. Add tenant-owned composite FKs, explicit tenant predicates, reviewed delete semantics, unique keys and bounded indexed queries.

Use opaque hashed server sessions, adaptive password hashing, deployed Secure/HttpOnly/SameSite cookies, CSRF/Origin validation and explicit role checks. Sensor token hash/rotation/revocation is separate from user authority. One-time secrets are no-store and never logged. Domain mutation and audit append share a transaction; serialize chain head/sequence and use versioned canonical encoding. Test concurrent writes, same-tenant foreign-parent misuse, every cross-tenant resource operation, role/session expiry/revoke, CSRF and empty/prior migration upgrades. Privileged full rewrite or tail deletion is not ruled out by an unanchored hash chain.
