# 20 — Project Structure and Implementation Notes

## Proposed tree

```text
mediguard/
├── AGENTS.md  README.md  package.json  pnpm-workspace.yaml
├── .nvmrc  .python-version  .gitignore  .env.example  Makefile
├── apps/
│   ├── web/{app,components,features,lib/api,tests}/
│   ├── api/{pyproject.toml,alembic,src/mediguard_api}/
│   ├── sensor-forwarder/{pyproject.toml,src/mediguard_forwarder}/
│   └── simulator/{pyproject.toml,src/mediguard_simulator}/
├── packages/{contracts,detection-rules}/
├── infra/{compose,zeek}/
├── data/fixtures/
├── scripts/
├── tests/
└── docs/
```

## Backend module layering

Within each API module: `schemas.py` (Pydantic), `models.py` (SQLAlchemy), `repository.py` (tenant-scoped queries), `service.py` (business logic), `router.py` (FastAPI boundary only), `tests/`. Avoid circular dependencies; place shared code in `shared` only if genuinely shared.

## Core data entities

`tenants`, `users`, `sessions` (or equivalent), `sensors`, `sensor_credentials`, `devices`, `device_identity_mappings`, `baseline_peers`, `network_events`, `alerts`, `alert_evidence`, `incidents`, `incident_notes`, `audit_events`, optional `ai_investigation_runs`.

Use FKs, unique constraints, indexes for tenant/time/device/status and reviewed delete semantics. Do not store huge source JSON blobs.

## Frontend feature folders

`auth`, `overview`, `devices`, `sensors`, `alerts`, `incidents`, `baselines`, `audit`. Keep tokens/shared primitives central; no one-off styles without design-system reason.

## Build order

Contracts and migrations → ingestion service → identity mapping → deterministic rules → analyst APIs/UI → optional AI and integrations. Build one end-to-end vertical slice before adding breadth.
