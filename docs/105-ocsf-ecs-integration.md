# Checkpoint105: Integrate local OCSF/ECS adapters

Status: primary local integration and scoped acceptance complete. The checkpoint
commit is identified in Git history; delivery and release acceptance remain open.
Base a8296d3; independent adapter tip8ce91a8 is integrated without changing its bytes.

## Requirement and scope

Retained MG-083, FR-007/019/020 and NFR-003/004/006/010 under ADR-0004/0009/0010
and [ADR-0041](adr/ADR-0041-local-network-metadata-adapters.md). Preserve every
retained feature and MG-084 delivery/destination authorization. The existing user
instruction authorizes routine independent implementation and deliberate primary
integration, not SIEM disclosure, provider enablement or release acceptance.

Integrate the complete accepted independent branch, including its user-approved
dev dependency wiring, as one primary checkpoint. The original six independent
commits remain available in Git: ee48050,13a350e,a9e68df,a523f63,06cc3cb,8ce91a8.
They add two runtime adapter files, offline upstream schemas/licenses/manifest,
meaningful schema/precision/boundary/package tests and adapter-specific docs.
No existing primary API/auth/detection/storage/ingestion/UI module is replaced.

The pure adapter accepts existing typed CanonicalEvent and trusted SourceContext,
revalidates both and emits one deterministic bounded JSON document,16384 bytes.
Only currently reviewed fixture-mode metadata with null observed application
service is supported. Canonical and source tenant/sensor/session/segment/fixture
must agree. SourceContext is constructed by the future authorized caller; equality
checks are not an authorization mechanism. No new public endpoint or delivery.

Pin OCSF1.6.0 Network Activity4001/Traffic6 and ECS9.2.0. Preserve exact original
facts in a closed namespace; standard fields explicitly omit unrepresentable
precision or unsupported semantics. Original counters remain exact decimal strings
in retained facts, timestamps remain UTC microseconds and source/receive clocks
stay distinct. Never infer application, direction, exact ICMP protocol, actual
TCP/UDP port semantics for ICMP, compromise, clinical impact or missing counters.
Severity/evidence confidence remain absent/unknown and separate from identity.

## Inspection and implementation plan

Inspected AGENTS/state/roadmap/backlog, canonical/source contracts, privacy,
architecture, relevant ADRs, manifests/locks/migration0020, current services,
the complete independent runtime module, tests, mappings and handoff. Reviewed
official OCSF class documentation and ECS event semantics. Versioned ECS web
retrieval cache misses are not verification failures of the pinned local artifact;
offline tests must verify exact upstream byte hashes and definitions themselves.

1. Record clean primary HEAD,509 original source hashes, private3, stash and ready
   services before changes. Inspect exact branch diff and dependency records.
2. Squash-integrate the accepted independent branch without automatic commit.
   Preserve checkpoint103/104 and all unrelated primary files. Publish its local
   mapping decision as ADR-0041 with explicit supported-field and delivery limits.
3. Use ordinary locked offline workspace sync. Run the complete adapter suite and
   broader non-PostgreSQL functional gate, whole Python lint/format/strict typing
   and unchanged generated API/client contract checks. No weakened assertions.
4. Build current API/contracts/runtime distributions. Install wheels in an owned
   isolated environment, run all adapter tests from the extracted API source
   archive with repository test setup excluded, and verify actual imported paths
   and exact installed adapter bytes. This is not fresh-machine acceptance.
5. Audit the complete new hashed Python dependency export and prove all five new
   schema-test packages are absent from production. Scan changed text with the
   existing secret detectors, preserving the prior full scan/unchanged-file fence.
6. Update global MG-083 traceability/risk/roadmap/state and generated inventory;
   verify private files/stash/services and exact staged scope; commit checkpoint.

## Initial observations

Primary clean source and existing private3/stash match checkpoint104; API/web are
actually ready. All81 existing package name/version/source identities and80
non-workspace package records match the independent tip exactly. Workspace lock
metadata changes only the intended jsonschema4.26.0 dev declaration. New exact
packages: attrs26.1.0,jsonschema4.26.0,jsonschema-specifications2025.9.1,
referencing0.37.0,rpds-py2026.9.1. An initial overly broad record-equality guard
stopped before mutation on that expected workspace declaration; its corrected
preflight checks the two precise dev fields rather than weakening identity checks.

No current primary integration test, package, audit or checkpoint result is inferred
from the independent chat's543/114 passes. Record actual outcomes below. Prior
full native/browser/build evidence applies only to unchanged source and its stated
scope. MG-084, MG-071-075, MG-099/107/109 and every original release gate remain.

## Verification results

All853 non-PostgreSQL/non-capacity functional cases pass116.61s pytest/119.57s
driver,895 explicitly deselected, zero failures/errors/skips and warnings treated
as errors. This is not execution of the deselected native/capacity cases. Exact519
frozen inputs match. Complete adapter tests are included in that run.

Current API/contracts/runtime distributions build offline3.20/2.53/2.51s. API wheel
has122 members and119 exact current source modules, including checkpoint103/104
integrity/bundle code and both new adapter files; no private runtime files. All114
adapter tests pass from the extracted source archive using installed wheels and
Python-I, rootdir/confcutdir limited to that archive:7.29s pytest/12.33s driver,
19.44s complete isolated installation/verification. Actual imported adapter resides
in the owned wheel environment and its SHA256 equals the integrated source. This
is reproducible local wheel/archive evidence, not a fresh machine or remote CI.

Whole Python Ruff/format pass274 files; strict typing151 source files passes.
Generated OpenAPI and browser client drift checks pass, unchanged77 total/68
browser operations. No public API, UI, migration, detection or existing source
contract change. Current installed API wheel SHA256:
06bcdfecb9d2e79af4e7517c15aafe633ff02661c6008f6dadcf33f4b3b263a8.

Hash-locked79-package Python audit passes10.61s, zero findings or skipped packages.
All five new schema-test packages are absent from the complete production export.
Existing package identities/artifact metadata remain as verified in preflight;
only workspace dev declarations and five new test records change.

No service, database, capture mode, provider or external destination is enabled.
No full sprint, tier or application completion follows. Current full native,
browser, capacity, production web build, remote CI and independent release gates
are not newly executed by this pure local integration. Their prior evidence is
retained for exact unchanged files and its stated scope; final application release
still requires its complete original acceptance. Primary integration adds no
permission to disclose metadata or use the standards projection as AI facts.


## Final preservation and rollback

All13 developer readiness checks pass after normal dependency sync; no service
restart or database maintenance. Final inventory has711 paths and517 checked local
links. Seven unchanged configuration/fixture/JS-lock inputs and three original
Zeek patch hashes pass; Python lock changes are limited to the reviewed dev closure.
All519 frozen inputs, private3 and original stash match. Existing UI, API contract,
security and detection behavior are not inferred from schema conversion alone.

Changed scope is the exact14-file independent adapter branch, this checkpoint and
ADR-0041, global privacy/risk/sprint/backlog/roadmap/environment/traceability/state
updates and generated CONTENTS. No hand modification of upstream schema artifacts,
generated requirement locks or changelogs. Final changed-text secret scan and
normalized staged comparison precede the local checkpoint commit, with no push.

Rollback has no stored-state or schema conversion. Remove the unused local adapter
only when no new consumer depends on it; reverse the test-only declaration through
the normal dependency generator and recheck old package identities. Preserve every
checkpoint103/104 evidence-integrity fix and the local evidence-bundle API. No
unreviewed egress, source mode or production dependency was enabled to roll back.


Final changed-text secret scan:23 files,0 findings,4.00s using unchanged standard
detectors/filters. Public gzip schema bytes are verified against the pinned
upstream hashes by the complete114-case suite. Final documentation confirmation
and normalized25-file staged/source/private/stash checks pass before committing.
