# Checkpoint97: Private saved-filter API

Status: locally verified server increment; real PostgreSQL and native application
acceptance pass across the recorded runs. Scope: MG-097, FR-015/018/019,
NFR-002/005/006/012 under [ADR-0038](adr/ADR-0038-private-saved-filters.md).
This server increment does not finish saved filters, richer notes or MG-097.
Every retained [roadmap commitment](28-implementation-roadmap.md) remains.

## Behavior and authority

An authenticated user can create, list, read, replace and delete private named
predicates for events, alerts and incidents. Preferences belong to the current
tenant and user; administrators cannot read or change another user's preference.
Events require current analyst/admin authority. Viewers can manage their own
alert/incident preferences. Role changes revoke sessions through the existing
account flow and do not grant access to previously owned event preferences.

The closed discriminated selection reuses the same resource filters as the real
metadata lists. No cursor, page size, result, credential, arbitrary query, tenant
or owner can be submitted. Absolute dates remain absolute. Applying a preference
runs the existing authorized query against current retained data. Reference IDs
must belong to the current tenant when saved/changed; later archival or removal
can produce empty results without granting access or freezing evidence.

Names normalize to NFC and trim, with 1..64 Unicode characters and no controls,
line or paragraph separators. Names are case sensitive and unique per tenant,
owner and resource. Each resource permits 50 preferences per user. Query and
storage bounds are independent of other users and resources; an over-quota
corrupt stored collection fails closed rather than returning an unbounded page.

`GET /api/v1/saved-filters?resource=events|alerts|incidents` requires exactly one
resource. Items sort by name and UUID. `GET /api/v1/saved-filters/{filter_id}`
requires the owned UUID. `POST /api/v1/saved-filters` accepts name and selection
and returns HTTP201 with a server-generated UUID. `PATCH` replaces name/selection
with the expected version. Resource is immutable. `DELETE` accepts the expected
version and returns the owned resource/version receipt. Every mutation requires
current cookie, exact Origin and CSRF; no automatic mutation retry is introduced.
A missing/foreign object is HTTP404; current role denial is HTTP403.

Stale versions and duplicate names conflict. A true no-op keeps version and audit
unchanged, including at the maximum int32 version; an actual change at that limit
conflicts. Deletion removes the stored predicate, not other records or old audit.
An uncertain create/update/delete requires fresh owned review before another
explicit attempt. No client-created identifier or resurrection shortcut exists.

Three-second SQL and one-second lock deadlines apply through existing current
authorization and domain SQL. Reads retain existing shared read budgets; dedicated
writes permit 30/user and 300/tenant per minute. The existing transaction/authority
lock order serializes concurrent quota and version decisions. Request bodies are
bounded to 8192 bytes before parsing, including item paths and slash aliases.
Storage enforces tenant/owner composite ownership, name uniqueness, known resource,
schema/version bounds, JSON object/key and 4096-byte bounds. Reads validate stored
canonical content and fail safely on corruption instead of returning raw JSON.

Successful `saved_filter.created`, `.updated` and `.deleted` share the domain
transaction and existing hash-chain encoding v1. Minimized metadata contains only
outcome, changed field names and reason. Names, predicate values and addresses
are absent from audit metadata. Audit/commit failure rolls back both effects.
Preferences remain sensitive metadata; deletion does not prove backup erasure.

## Implementation and compatibility

Migration0019 adds only saved_filters. Empty/prior upgrades and model parity are
checked against real PostgreSQL. A nonempty downgrade refuses destructive loss.
The developer upgrade stopped only verified MediGuard API/worker trees, compared
all 50 old table counts/fingerprints within the migration transaction, verified
an empty new table and model parity, then restarted with sanitized runtime inputs
and external AI disabled. The existing web origin stays 127.0.0.1:3001.
No reset, reseed, credential change, new dependency or external enablement occurs.

Shared EventFilters/SearchFilters/AlertFilters/IncidentFilters retain the previous
cursor serialization order and absent-port context, including port zero. Exact
byte assertions and existing metadata regressions protect compatibility. Contracts
are generated through the existing task: 76 total and 67 browser operations, all
classified by actual authorization. Five new operations retain cookie/CSRF rules.
The real wire gate exercises all three resources and CRUD through generated
JavaScript request/response validators, with 172 actual wire samples.

## Verification ledger

Initial endpoint acceptance was red with HTTP404, then passed after the feature.
The first expanded run passed 53 cases and exposed a duplicate resource query
that silently selected the final value. The route now rejects that ambiguity.
The next focused run passed 93 cases, including real wire and authority deadlines.
The subsequent new-domain acceptance passed 85 cases, including final commit-
rollback and actual saved-query application/current-role checks. Two additional
Unicode separator cases were red before correction; all 25 selected name/input
cases then passed. These are actual separate runs, not a whole-suite claim.

The first broad regression exposes the exact old schema inventory's missing new
table. Only saved_filters was added to that expected set; model-drift and every
old table assertion remain. Its corrected exact test passes. The final complete domain/foundation run then
passes all 106 cases in 182.12 seconds, with a standard JUnit receipt and no
failure/error/skip. The broad affected-area run records 651 passes and its one
schema-inventory failure in 752.41 seconds. The whole corrected foundation file
is included in the 106-case run. Do not describe the broad run as uninterrupted
green; all original failure logs remain in artifacts/checkpoint97-*.log.

All 200 existing Chromium desktop/mobile application cases pass in 668.51 seconds,
with zero retries and owned resources cleaned. This protects the current UI and
generated contracts; it is not saved-filter UI acceptance, which remains next.
Proofs include checkpoint97-final-domain-junit.xml, checkpoint97-regression.log,
checkpoint97-full-app-proof.json and checkpoint97-full-app.log.

The initial full static gate passes Ruff/format and strict mypy over 142 source
files plus frontend lint/types. All 276 client cases, frontend formatting and
production build pass using pinned Node24.22.2 and pnpm10.33.4. All 13 doctor
checks pass after the developer migration. The final API was reloaded after the
Unicode correction; public readback verifies 76 operations/67 browser operations,
readiness and anonymous saved-filter HTTP401 without creating developer records.
API launcher24444 and worker11196 are recorded in checkpoint97-runtime-readback.json;
revalidate actual process identity before acting. No fresh dependency scan, capacity,
remote CI, fresh-machine or independent release conclusion is inferred.

The complete standard secret scan initially reported five unchanged public
identities: two 40-character commit fields, two input SHA256 fields and the
exact zeek/auxil/prometheus-cpp/WORKSPACE source path. All five files/locations
match HEAD. Existing CI invokes this scanner, so narrow exact-repository-file/
field/width filters and one exact public path were added, with all six filter
tests passing. Negative checks retain other files, secret keys, malformed widths,
altered paths and appended secret fields. No entropy detector, whole file or
folder is excluded; source inputs and workflow remain unchanged. The first corrected full scan eliminated those five findings and exposed the
same exact public filename literal in the filter and its test. Two standard
next-line annotations document only those public literal lines. All six filter
cases and targeted scanner checks then pass. The final standard whole-source gate scans all657 source files and passes with
zero findings in130.5 seconds (checkpoint97-secret-scan-confirmed.json/log).
Final handoff checks cover663 inventory paths,505 documentation links, eight
unchanged protected runtime/fixture/lock files and three source patch hashes.
Repository-private files match checkpoint96 and the original user stash remains.

## Next work and remaining limits

Next: MG-097 real light Hugeicons saved-filter controls, reload persistence,
explicit apply/update/delete, current session/resource reset, strict matching
receipts and unknown-outcome handling, keyboard/Axe and actual browser evidence.
Safe richer notes remain a separate retained increment. Finite tests do not
establish zero defects. R-003/006/014/026/027/028 remain open for sensitive metadata,
production retention/authorization, availability and coordinated deployment.
MG-070..075 provider gates, MG-080/081/098 and all other retained P1/P2 work,
MG-107/064/065 runtime/release work and independent assurance remain required.
