# 17 — Deployment and Release Strategy

[Checkpoint91](91-compile-input-provenance-and-retention.md) retains the exact
compiler/source/runtime images locally and verifies truncated-load rejection and
same-engine reload. This does not establish cold/fresh-machine or off-host
recovery. Compiler-input evidence supports later complete embedded attribution;
all advisories and independent release gates remain. No images are published.

[Checkpoint90](90-locked-runtime-packaging.md) qualifies an inactive locked
runtime with preserved package payload, native/strict parity and current scans.
All 12 full scanner findings/two HIGH-rated IDs remain. Compiled embedded SBOM,
advisory assessment, source/runtime artifact retention and independent release
precede promotion. No registry publication, deployment or release is authorized.

[Checkpoint89](89-source-staging-verification.md) verifies a complete maintained
source recipe and scoped staged/native provenance. This is a compiler/source
image, not a promoted runtime. Locked runtime packaging, strict header parity,
compiled embedded SBOM, all advisory dispositions and independent release gates
remain required. No publication, deployment or full application completion.

[Checkpoint88](88-binpac-literal-bounds.md) qualifies an internal compiler source
correction and native regression, not a new runtime or accepted release. Prior
compiler/runtime advisories remain. Complete source/packaging/strict parity/
compiled SBOM and independent gates still precede promotion or deployment.

[Checkpoint87](87-source-repository-metadata.md) qualifies source metadata and
real configuration, not complete compilation or a runtime. Diagnostics and all
prior compiler/runtime findings remain. No image promotion, waiver, publication,
deployment or release acceptance; compiled SBOM and independent gates remain.

[Checkpoint86](86-linked-source-build.md) verifies a linked native regression
harness after actual path/init failure diagnosis. No new runtime candidate,
compiler advisory disposition, promotion or release is accepted. Full source/
runtime/compiled embedded SBOM and independent gates remain required.

[Checkpoint85](85-maintained-zeek-source-build.md) maintains the source inputs
and isolated candidate recipe, with compiler failure evidence and focused probes.
The linked full build and native/runtime/compiled SBOM/advisory acceptance remain
open. Compiler findings from checkpoint84 are retained. No compiler/runtime
promotion, publication, deployment or full application completion is accepted.

[Checkpoint84](84-ubuntu-compiler-remediation.md) adds a newer frozen compiler
candidate with actual libxml2 binary and native/package evidence. Eight selected
HIGH and full 261 findings/two critical header-source advisories remain. No
compiler/runtime promotion, VEX, waiver, deployment or full release is accepted.
Complete source build/compiled SBOM and independent gates remain required.

[Checkpoint83](83-locked-zeek-build.md) supplies a maintained compiler foundation,
not a new runtime candidate or release. Locked archives/installed graph, offline
native execution and rejection controls pass. Full source rebuild/compiled SBOM,
runtime security/parity and independent gates remain; no deployment/pin changes.
Its compiler security gate fails 172 HIGH/one CRITICAL. Retain all 640 findings;
qualify fixed compiler components before using a compiler for release rebuilds.

[Checkpoint82](82-util-linux-runtime-assessment.md) qualifies an unactivated
distribution-preserving helper backport, normal package and fresh installed
provenance. Its source-level regression is not privileged namespace assurance.
Strict metadata parity passes; all 13 findings/four cross-vendor HIGH CVEs,
omitted base documentation and full embedded/recipe/independent gates remain
visible. No active image/CI pin or deployment changes.

[Checkpoint81](81-embedded-sqlite-candidate.md) qualifies an unactivated embedded
SQLite update with publisher-exact source, C warning resolution and actual
core/Broker native parity. The selected zero HIGH/CRITICAL scan retains all
13 findings/four cross-vendor HIGH CVEs. Automatic scanning omits embedded SQLite;
the component record supplements but does not complete the SBOM. Locked build,
remaining component/independent release work and active runtime gates stay open.

[Checkpoint80](80-cares-source-remediation.md) qualifies a further unactivated
c-ares source candidate with the same Zeek/Broker/BinPAC binaries and strict
header behavior. Zero distribution-selected HIGH/CRITICAL does not close the
13 full-SBOM findings/four cross-vendor HIGH CVEs. Complete embedded/source/
recipe, independent review and unchanged active-image gates remain required.

[Checkpoint79](79-current-acceptance-refresh.md) refreshes complete local
backend/browser/resource acceptance and the production web build after a real
baseline loading correction. This supplies executable local evidence, not a
release, deployment or independent assurance. Active Zeek pins, image/source/
embedded/recipe assessment and all retained production/P1/P2 gates remain open.

[Checkpoint67](67-zeek-security-update-candidate.md) supplies a separate patched
Zeek candidate, strict header parity and159-component CycloneDX1.7 SBOM.
Same-DB image gates still fail: original193 and candidate160 HIGH/CRITICAL
(8/5 critical). Candidate activation/release is not accepted. Checked review
binds report/DB/image/archive/Dockerfile/native-proof/SBOM digests. All existing
payload/live/independent/production/full-application gates remain required.

## Environments

- `local`: workstation, synthetic fixtures, local-only cookie/TLS allowances.
- `ci`: ephemeral DB, deterministic fixtures, no external data egress.
- `demo`: isolated network, synthetic data, generated demo credentials, AI off unless explicitly configured.
- `pilot` (future): customer-managed environment, reviewed capture point, security/privacy/legal approvals, supported upgrade/backup/incident process.

## Container and secret handling

- Pin base images by version and digest for release builds.
- Run non-root where practical; read-only FS and drop unnecessary Linux capabilities.
- Zeek capture may require elevated packet capture privileges; isolate them to sensor host/container, never API/web.
- Secrets live in a deployment secret manager; `.env` is local development only.
- Expose only required ports; do not publish PostgreSQL.
- Separate migration job from API runtime where possible.

## CI pipeline

1. Install from lockfiles.
2. Format/lint/typecheck.
3. Unit tests.
4. API integration tests with ephemeral PostgreSQL.
5. Detection scenario tests.
6. Frontend/accessibility tests.
7. Production builds.
8. Secret and dependency scans.
9. Container scan and SBOM generation.
10. Provenance/signing where available.

A critical known vulnerability blocks release unless a reviewed, time-bounded risk exception exists.

## Database migrations

The minimum local recovery gate has actual evidence in
[checkpoint63](63-local-backup-and-restore.md). Its same-user encrypted synthetic
restore does not establish managed/off-site DR or pilot readiness. Image scan,
repeated performance/scenario, independent review and all retained gates stay
open; no release/deployment is authorized by this rehearsal.

Every schema change is an Alembic migration. Test from empty DB and previous release schema. Destructive migration needs backup/rollback plan. Never edit an already-applied migration; create a forward migration.

## Release artifact

Include version/tag, source commit, lockfiles, container digests, SBOM, scan reports, migration set, test report, release notes, known limitations, deployment config and rollback instructions.

## Pilot readiness

A hackathon demo is not a pilot. Pilot requires independent security review, privacy/legal assessment, supported deployment, customer network approvals, operational support, logging/retention, incident response, backup/restore and agreed service objectives.
