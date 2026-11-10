# Bound mutation authorization before database locks

Status: reproduced MG-061 hardening, dependent on committed settings API01bd1f2.
FR-018/019; NFR-002/004/005/006/012. Follow implementation/database-auth skills
and existing ADR-0007/0011/0034. Preserve all features and review gates.

Inspection shows read authorization sets three-second SQL/one-second lock
deadlines after cryptographic locator validation, before tenant/head/session/user
queries. Writes acquire those locks before any domain deadline. A later route
deadline cannot bound that earlier wait. This is an availability hypothesis until
reproduced against actual HTTP and PostgreSQL; do not claim a fixed defect until
corrected evidence and complete affected regression pass.

Actual reproduction: **6 failed in23.17s**, driver7837 terminal1,
`artifacts/mutation-authorization-reproduction.log`. All two-operation/three-row
cases waited past2.25 seconds and returned HTTP200 after the test-owned lock was
released, rather than failing within the existing one-second policy. Owned test
transactions/requests cleaned up normally. A minimal uncommitted correction
moves the same policy before both read/write authorization locks, preserving
cryptographic locator rejection before SQL. Corrected target: **132 passed in
258.49s**, driver37471 terminal0, `artifacts/mutation-authorization-targeted.log`;
six contention cases and all selected auth/audit/settings regressions. Ruff
lint/format217 files and strict mypy126 sources pass. Complete1109 backend is
running, driver81084, `artifacts/mutation-authorization-full-backend.log`.
This test/correction is outside the Settings UI checkpoint and its frozen
previously loaded application API; each has separate acceptance evidence.

Reproduce an administrator submitting a settings change or rotating a session
while another owned transaction holds the tenant audit head, browser session or
user row. Observe HTTP/elapsed time and transaction consequences. Never leave a
lock/test request running; release the test-owned transaction before joining it.

If reproduced, apply the existing deadline policy to protected mutation
authorization after locator proof validation and before the first SQL statement.
Keep invalid locators SQL-free, lock order and current-role/version/session checks
unchanged. A timeout must roll back and return safe unavailable without an audit
or domain change. Existing exact retry/unknown-response handling remains.

Gate: real six-case contention reproduction and corrected HTTP acceptance;
complete auth/audit/domain concurrency and backend PostgreSQL regression, all
operation wire validation, static/client/build/secret/dependency checks and
existing application journeys. No schema, feature or boundary change is planned.
Restart only the owned API after acceptance; worker logic remains unchanged.
Record actual evidence and commit separately from the Settings UI checkpoint.
