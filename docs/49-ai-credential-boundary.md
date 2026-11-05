# Repository-specific AI credential boundary

## Scope, inspection and decision

This checkpoint implements the user's explicit credential-source restriction
and a fail-closed configuration prerequisite of MG-071/075 under
[ADR-0008](adr/ADR-0008-ai-external-egress-disabled-by-default.md). It supports
FR-021 and NFR-003/004; optional AI remains unimplemented and gated. All features
in the [roadmap](28-implementation-roadmap.md) are retained.

Inspected AGENTS.md, implementation state, roadmap, backlog, requirements,
privacy/risk/AI specifications, ADR-0005/0008, API settings/factory, offline
OpenAPI exporter, package manifests, migration inventory and configuration/auth
tests. Initial checkout was clean at `08b94d4`. All 13 doctor/service checks
passed. No cable repository, provider-key value, global credential store,
profile or unrelated repository was opened. Existing records explicitly state
that no cable/OpenAI credential was accessed/used and external AI remains off.

The current settings model has no OpenAI/provider-key field and the API has no
OpenAI SDK dependency or provider adapter. Review found that `AI_ENABLED=true`
was nevertheless accepted in development, demo and production. Reject it in
every environment until a reviewed repository-specific adapter/credential
source and the existing egress gates are implemented. Explicitly setting false
continues to allow valid configuration. Supplying a key later is necessary but
does not itself satisfy provider/data/region/retention review.

## Implementation and verification design

Only the settings validation changes runtime behavior. No schema, migration,
credential, data, role, endpoint or generated contract changes. No new external
request path exists. Constructor, environment and explicit synthetic dotenv
enablement are rejected for all four environments. Regression cases also prove
AI-off configuration remains valid in those environments.

Subprocess tests receive generated dummy values in completely synthetic
environments. Windows children inherit only the `SystemRoot` installation path
needed by asyncio/Winsock; no host environment or existing provider key is
copied. Dotenv cases use an explicitly created temporary synthetic file. A
dummy `OPENAI_API_KEY` cannot enable AI or enter serialized settings, health
responses or OpenAPI; no OpenAI module is imported. AI-off API startup/liveness
and safe database-not-ready behavior remain operational.

The first focused test run failed 14 subprocess cases because removing the
Windows installation path prevented asyncio from initializing Winsock; the 20
existing cases passed. Added only `SystemRoot`, preserving isolation. An initial
lint/format check caught one long line; corrected it. A standalone API-only
mypy invocation reported nine untyped shared-package imports; the documented
full workspace command includes their sources and passes without exclusions.
These diagnostic failures are not application acceptance evidence.

Final focused gate: 34 passed in 22.10s. After adding the positive AI-off
assertion to all 12 enablement cases, the complete non-PostgreSQL gate passed:
318 passed, 490 deselected in 104.34s. Actual isolated PostgreSQL authentication
and every-browser-operation wire gate: 27 passed in 55.55s (35 operations/70
request-response pairs). Complete Ruff check/format passes for 171 files; full
strict workspace mypy passes for 100 sources. API sdist/wheel and unchanged
OpenAPI/generated browser drift checks pass (44 total/35 browser operations).
Current final source/service evidence is recorded in the
[state ledger](implementation-state.md). No full PostgreSQL, browser or
production web-build result from a previous checkpoint is represented as a new
run here; changed configuration is exercised by the applicable gates.

## Limits and next work

This guard does not establish the provenance of a future supplied key, provide
a provider adapter, validate AI claims or close R-009/R-010. No key is requested,
discovered or used. Keep AI off; MG-070–075 remain required for optional AI.
Existing payload-authorization and failed-image release gates are unchanged.

Next independent work remains MG-053/054/094: typed unified network/sensor alert
and incident evidence, then the full human/manual create/attach/notes/history/
status/reopen/assignment workflow and real light Hugeicons screens. The complete
application goal remains active. Commit this verified security checkpoint
separately as requested; no push/deployment is authorized by this change.
