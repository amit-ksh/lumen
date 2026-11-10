# Persistent workspace settings contract

Status: locally verified API dependency, based on 56f537a. MG-094 and retained
settings commitments; FR-018/019/020, NFR-002/003/004/005/006/010/012. Preserve
all other roadmap features and existing authorization gates.

Preflight: clean checkpoint 59, 144 real browser journeys plus final affected
desktop/mobile keyboard/Axe/visual acceptance, 224 client cases and fresh 13/13
doctor checks. Schema0017 and 67 total / 58 browser operations. Read AGENTS,
implementation/feature-plan/database-auth skills, requirements/contracts,
tenancy/auth/audit/session code, current migrations, role matrix, reference
settings panel and current runtime guards. No dependency change is needed.

Outcome: persist an administrator-reviewed workspace display-label override and
show truthful read-only boundary facts. Minimal workspace context is readable
by all currently authenticated tenant roles; writes and the Settings workspace
are admin-only. This permits a consistent owned workspace label in the shared
header without exposing secrets or granting configuration authority. All-role
GET `/api/v1/workspace/context` excludes approval actor/time, origin and version.
Full GET `/api/v1/settings` and PATCH `/api/v1/settings` require administrators.
These three operations bring the contract to 70 total / 61 browser operations.

## Reviewed decisions

1. Keep runtime settings separate. A closed PATCH accepts only expected version
   and display label. Never serialize runtime Settings or read provider keys.
   Dataset, external AI, accepted fixture sources, DNS/SNI, theme and retention
   readiness are explicit read-only facts from current implementation. They are
   not toggles or claims that gated features/retention are implemented. Retained
   policy/retention/AI features arrive with their actual reviewed consumers.
2. Use a separate tenant-owned workspace-settings table. Altering the existing
   Tenant model would break historical migration fixtures and mix a cosmetic
   preference with deterministic provisioning identity. Existing tenant name,
   slug, seed marker, evidence and audit rows remain unchanged. No backfill may
   invent an administrator approval or historical timestamp.
3. Before an override exists, GET returns the actual tenant-registration label
   as explicit inherited version0 with no update actor/time. GET creates no row
   or audit event. The first changed approval creates version1; later changes
   increment. Unchanged requests retain their version, including inherited0.
   Concurrent/stale requests conflict; unknown responses never auto-retry.
4. Authenticated tenant authority comes only from current server credentials.
   Updated-by has a composite tenant/user FK. Mutation and minimized typed audit
   append commit together. Safe strict input/query/body bounds, shared budgets,
   SQL deadlines and object/role/tenant/CSRF tests remain required.

[ADR-0035](adr/ADR-0035-workspace-label-settings-and-boundaries.md) defines the
contract and provenance. Additive migration0018 creates only the new preference
table. Validate empty and prior-schema upgrades, preserved source/evidence/audit/
seed data, real concurrent first creation/update, no-op/max-version, rollback,
current-role/session and foreign-actor rejection. There is no schema reset or
automatic migration of a shared environment.

Plan: reproduce missing GET/PATCH through real HTTP/PostgreSQL; implement typed
inherited/override projections, bounded thin routes, tenant persistence/audit;
generate contracts and validate every browser operation/variant. Run complete
backend, relevant static/client/build/security and existing browser regression.
Apply the verified additive migration only to the owned local development DB,
restart owned services and record actual readiness. Commit this dependency,
then implement the reviewed light Hugeicons Settings UI and header consumer.

Next: MG-094 Settings UI, then full native/scenario/capacity/restore/release,
larger audit verification/anchoring and every retained P1/P2 commitment. The
application goal stays active; no OpenAI/foreign/global credential, payload,
real capture, device control, push or deployment is authorized by this increment.

## Accepted local verification

Missing route was reproduced as404 in the real HTTP/PostgreSQL gate. The expanded
combined settings/constraints/foundation/provenance/OpenAPI/all-browser-wire gate
passes87 tests in122.76s (`artifacts/workspace-settings-targeted.log`). All61
browser operations validate142 real wire samples, retaining all previous ones.
Python lint/format216files and strict mypy126sources pass. All224 client cases,
web lint/format/drift/prototype sync and production build pass. Native browser/
prototype regression passes8 in13.2s. Both locked dependency audits report no
known vulnerabilities; the separate failed Zeek-image gate remains unchanged.
API wheel builds and includes all5 workspace modules. Existing full application
regression: **144 passed in8.8m**, zero retries, owned resources cleaned,
`artifacts/workspace-settings-app-regression.log`, driver96785 terminal0. Final
contract cases pass15 in1.50s after replacing a literal dummy key in a negative
fixture with a fresh UUID; unchanged scanner rules now report509 text files and
zero findings. Generated inventory contains515 entries and retains prior503.
Full backend: **1103 passed in 1944.81s (32m24s)**, no skips,
`artifacts/workspace-settings-full-backend.log`, driver37826 terminal0;
673 PostgreSQL / 430 other cases, independently confirmed by collection.
Native migration applies0018 only to the owned `mediguard_dev` loopback5432.
Its identity check first rejected an assumed name before any schema write.
Corrected upgrade preserves50 prior tables/509 rows, exact digests for45
non-secret fact tables, private bundle and audit validity; adds only the empty
override table and passes Alembic drift. New API12244/worker27900 launchers use
the runtime allowlist, retain web24700 and pass all13 doctor/service checks.
Native HTTP validates exact70/61 OpenAPI, all3 real roles, missing-auth rejection,
minimal context, admin-only full settings/write and inherited no-op without a row.
No migration reset, reseed or credential change occurred. Final source scan
covers 513 text files including four uncommitted UI preparation files, zero
findings. Checkpoint inventory has 515 entries; the associated 35-file API commit
excludes that UI preparation and preserves prior migrations/detection/ingestion/
forwarder/runtime and lockfiles. Staged whitespace/inventory/content checks pass.
The [dependent UI plan](61-workspace-settings-ui.md) is prepared; no Settings UI
acceptance is claimed here.

Deadline scope: existing read authorization is bounded before SQL locks. The
new domain write deadline starts after the existing mutation authorization
dependency. This increment does not change that shared dependency's earlier
write-lock wait behavior. MG-061 hardening must reproduce and bound that path
before full release acceptance; route deadlines alone are not evidence for it.
