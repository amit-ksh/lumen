# MediGuard product context

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

The user delegated routine technical decisions. Preserve accepted ADR-0003: Next.js/React/TypeScript, FastAPI/Pydantic/SQLAlchemy/Alembic and PostgreSQL, Python forwarder/simulator and Zeek. The initial developer route is native Windows with Docker Desktop; sensor work uses Linux/WSL. Exact versions live in manifests/locks.

## Users and purpose

Security analysts investigate observed network metadata, administrators manage inventory/sensors/baselines/access, and viewers read approved summaries. MediGuard connects fictional registered lab devices to passive observations and explainable deterministic alerts without device software changes. It supports human investigation; it does not establish device safety or clinical condition.

## Operating context

Synthetic isolated demo with three fictional profiles, static segment-scoped identity and a replay-first sensor. Workflow: review alert → inspect source/rule/configuration evidence → add note → human status change. Sensor heartbeat and capture visibility remain separate from device identity, evidence confidence and severity.

## Capabilities and constraints

The full feature ledger is [roadmap](docs/28-implementation-roadmap.md). AGENTS.md defines boundaries. No process/PID/firmware claims, payload analysis, patient data, active control or clinical advice. Optional AI is disabled by default and can only draft grounded investigative assistance. DNS/service enrichment and production integrations retain their existing review gates.

## Brand commitments and evidence

User explicitly requests a light dashboard, large icons and use of the references folder. The supplied Mediq HTML supplies neutral/green surfaces, soft controls and readable typography; its patient-care content is not product truth for MediGuard. The supplied video is a visual reference only. There is no customer evidence or certification. Finite synthetic performance measurements are recorded in the implementation state; they are not a production SLA.

## Assumptions

Desktop is the main investigation surface, with responsive mobile review. This is inferred from the dashboard workflow; no field-device or clinical-use claim follows. Use the user's delegated direction without a design interview. Keep known limitations and synthetic provenance visible.
