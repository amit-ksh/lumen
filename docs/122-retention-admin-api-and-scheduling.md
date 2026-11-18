# Checkpoint 122 - Source retention administrator API and scheduling

MG-066 and NFR-011. Base a5f3dcc on codex/mg066-retention.
[Retention plan](mg066-retention-plan.md),
[ADR-0045](adr/ADR-0045-source-retention-state.md) and
[API surface](19-api-surface.md).

## Scope

The API exposes seven tenant administrator operations for policy, a paginated
candidate list, selected-source eligibility, explicit approval, run status and
retry. Requests use the existing authenticated browser role and request
budgets. Mutations also require Origin and CSRF checks and have a 4096-byte
body limit. All run projections use decimal strings for the revision and
observed counters. The workspace Settings summary shows the actual policy
state. The shared workspace context keeps approval details private.

The candidate page is an indexed tenant/source list. Full eligibility checks
one selected candidate. Approval checks the requested policy version and
recomputes eligibility under the writer and work-row locks. Retrying an
approved intent can recover the same run ID. Cleanup continues on that existing
approval if the policy is later disabled. A fresh policy revision cannot
schedule work by itself.

The existing worker drains one action per tenant visit. It rotates priority
over the four existing detection queues and retention. A retention action
shares the job budget, including checked failure and recovery paths. Idle
retention polling takes no tenant writer lock. Claim rechecks readiness once
the lock is acquired. Worker outstanding and failure totals cover approved
retention runs.

## Scoped evidence

The first focused result had 59 passes and one failure. The failure came from a
test expectation that an existing page-limit validator would reject a leading
zero. The shared parser accepts a bounded decimal digit sequence. The regression
now rejects fractional limits, overflow, repeated parameters and unknown
parameters. Both corrected integration cases pass in 12.73 seconds.

The PostgreSQL-backed wire test passes in 22.72 seconds. It verifies 196
request and response samples against the generated JavaScript validators.
All 76 browser operations are covered, including the seven retention operations.

The developer health check passes all 13 checks. The developer database, test
database and fixed local SIEM fixture receiver are healthy. The developer app
uses the accepted prior schema.

The final affected native suite passes 368 tests in 1235.39
seconds with zero skips. It covers the retention lifecycle and guards, source
completion, workspace settings, detection and sensor visibility workers, audit,
administrator authorization and both generated and live wire contracts.

The existing Settings desktop and mobile browser suite passes 20
journeys in an owned test schema. The scope is the current settings and
boundary presentation. The next checkpoint adds the retention controls and
their own browser paths. The test database schema and synthetic accounts were
cleaned up by the harness.

Python lint and format for 306 files, strict typing for 165 sources, targeted
Prettier and ESLint, both generated contract checks, 337 client tests and the
pinned Node 24.22.2 production build pass. The first packaging invocation
disabled build isolation in an environment without Hatchling. The standard
isolated offline build passes for sdist and wheel. Exact bytes of all 10
changed Python modules match the wheel entries. The source scan found zero
secrets in 18 changed application and contract files. Reports are under
artifacts/checkpoint122-* in the retention worktree.

The developer runtime source matches bc6c094. All three private file hashes
and the old stash match the established baseline. Developer data retention
stays unconfigured. All package manifests and lockfiles are unchanged.
The full dependency advisory and release review gates remain open.

## Next

Build the light Hugeicons administrator workflow for policy, preview, explicit
source approval and versioned retry. Verify safe reconciliation after an
unknown response and the desktop, mobile and accessibility paths. Keep the
developer rollout gated on coordinated source-retention acceptance. Continue
later MG-066 retention entities and the MG-075/084/099/107/109/111 and full
release gates.
