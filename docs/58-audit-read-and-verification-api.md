# Audit reads and bounded verification API

Status: locally verified, based on b2488c3. MG-056/062/094;
FR-018/019/020 and NFR-003/004/005/006/010/012. No feature is removed.

Preflight: checkpoint 57 committed after 124 actual browser journeys, 185 client
tests and 43 auth regressions passed. Git was clean. Read AGENTS, implementation,
feature-plan and database-auth skills, requirements, architecture/contracts,
threat model, runtime topology, current audit/auth/pagination/router code and
real PostgreSQL tests. Schema0017 and the existing audit append/verification
encoding remain authoritative. Normal database/API/worker/web are preserved.

Missing dependency: the core database chain verifier is not an HTTP API. Add
admin-only GET event pages/detail and GET local verification. Event pages order
by descending exact sequence, use existing signed actor/tenant/purpose/filter
cursor machinery and cap at 100. Select only the authenticated tenant, even for
foreign IDs/filter values. Expose bounded typed redacted metadata, never raw
requests, passwords, session/sensor credentials, notes or network payloads.
Sequence/head values travel as decimal strings to preserve bigint precision.

Verification stays read-only and uses the existing shared chain-head lock.
Return distinct verified, invalid and incomplete variants with checked count,
bound, observed head/hash and check time. The existing 10,000-entry ceiling is
explicit: exceeding it is incomplete, never verified or proof of tampering.
Altered/gapped/head-mismatched history is invalid. A missing head prevents
authentication and remains safely unavailable. SQL/lock timeout or
malformed projection is safely unavailable. It is local chain evidence only;
privileged rewrite/tail deletion cannot be ruled out without an independent
anchor. Larger asynchronous verification and independent anchoring remain
retained work, not claimed by this bounded read endpoint.

Plan: reproduce missing routes through the real API/PostgreSQL fixture; add
strict contracts, thin authorized routes, projections and existing cursor reuse;
enforce shared read budgets plus a smaller verification budget and SQL/lock
deadlines. Test tenant/role/session/object negatives, paging/filter/cursor
binding, exact large sequence strings, immutable reads, valid/invalid/incomplete
chains, concurrency/deadlines and safe errors. Generate contracts using the
existing generator and verify every browser wire operation. Run full backend
regression, frontend client/static/build, scans and environment checks. Record
actual results, update risk/traceability/API/roadmap/state and commit.

No migration, detection, ingestion, provider or session authority change is
planned. Real HTTP lock reproduction found that route-local deadlines ran after
authorization acquired head/session/user locks. Read-only authenticated
transactions now set three-second SQL and one-second lock deadlines before
identity resolution; mutation authority and lock order remain unchanged. This
applies to all protected reads and requires full auth/browser regression.
The real audit UI follows this dependency. Persistent closed settings,
full native/scenario/capacity/restore/release, P1/P2 and external gates remain.
AI stays disabled; no other-repository/global OpenAI credential is read or used.

Initial evidence: the first real route test failed HTTP404, then passed after
implementation. Expanded audit run: 38 passed / 1 failed in 66.61s; the missing
head was already authentication-unavailable, which is preserved rather than
bypassed. A stricter HTTP lock reproduction failed in 7.00s because the route
deadline was too late; the authorization deadline correction is above. Initial
mypy caught projection constructor types; explicit Pydantic boundary validation
fixes those. A first manual mypy invocation omitted packages/runtime/src and
scripts; final verification uses the repository's complete configured targets.

Initial full regression found the timeout setup made a database query for an
invalid cookie locator. Focused actual HTTP reproduction failed the existing
zero-query boundary. Move the timeout setup immediately after cryptographic
locator validation in session resolution, before tenant/head/session/user SQL.
Invalid proofs still reject without a database query. Mutation behavior is
unchanged. The initial full run is diagnostic only; accepted complete regression
must use this correction and retain the original test unchanged.

## Accepted local evidence

- Full backend: **1038 passed in 1641.97s (27m21s)**, no skips,
  `artifacts/audit-api-backend-accepted.log`, driver59963 terminal0; 623
  PostgreSQL / 415 other cases. Initial full
  diagnostic is retained as **1037 passed / 1 failed in 1690.49s**, driver90434
  terminal1. The original invalid-locator test remains unchanged and passes.
- Targeted real auth/audit/all-operation wire: **88 passed in 159.10s**,
  `artifacts/audit-api-auth-corrected.log`. All 58 browser operations and 136
  real request/response samples validate, including all three verification
  variants. Real PostgreSQL exercises tampering, missing head, tenant/current
  role/session/cursor, rate/deadline and concurrent head/append behavior.
- Existing full application browser regression: **124 passed in 7.5m**,
  zero retries, `artifacts/audit-api-app-regression.log`; owned resources cleaned.
  Separate native transport/prototype: **8 passed in 12.9s**,
  `artifacts/audit-api-browser-transport.log`. This is existing UI regression,
  not acceptance of an audit screen.
- Typed client: **202 passed**, 17 new. Python lint/format covers 207 files;
  strict mypy covers 121 sources. Frontend lint/types/format/production build,
  generated API drift and prototype sync pass. The dependent audit UI's later
  work is outside these checkpoint counts.
- Both locked dependency audits report no known vulnerabilities. Source secret
  scan: **492 text files / zero findings**, `artifacts/audit-api-secrets.log`.
  The generated 498-entry inventory retains all prior 490 entries.
- All 13 pinned doctor/service checks pass. Only the verified owned API process
  was restarted; launcher24920 replaces30500, worker1248/web24700 are preserved.
  Native API reports 67 total / 58 browser operations and HTTP401 for all three
  unauthenticated audit reads. Existing normal DBs/data/volumes remain intact.

Direct Git review confirms existing audit models/hash encoding, migrations,
detection, ingestion, forwarder, runtime, lab producers and locks unchanged.
Only the reviewed read deadline placement changes existing session code.
Next: MG-056/057/094 real audit UI; persistent allowlisted settings API/UI;
all retained larger-verification/anchoring/native/release/P1/P2 and external
gates. This checkpoint closes no whole sprint or full application goal.
