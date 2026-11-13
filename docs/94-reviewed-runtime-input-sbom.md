# Checkpoint94: Reviewed runtime/input CycloneDX SBOM

Scope: MG-107/064/065 and R-029 under [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md)
and the full [retained roadmap](28-implementation-roadmap.md). Preserve the actual
scanner data, bind source/image evidence, emit a standard artifact, validate
positive/negative controls, then commit. No product contract/schema changes.

## Command and output

The maintained [command](../scripts/generate_zeek_sbom.py) uses standard-library
code and the existing reviewed artifacts. From the repository with its existing
virtual environment, run the following as one PowerShell command:

```powershell
.venv\Scripts\python.exe -m scripts.generate_zeek_sbom --scan-sbom artifacts/zeek-security-scan-86226adcde7b4d47811489a81f48e270/sbom.cdx.json --compile-inputs artifacts/checkpoint93-maintained-component-inputs.json --image-archive artifacts/zeek-security-scan-86226adcde7b4d47811489a81f48e270/candidate.tar --output artifacts/checkpoint94-reviewed-runtime-inputs.cdx.json
```

Exact proof command: artifacts/checkpoint94-final-generation-proof.json. Output
is 311,130 bytes, sha256:8a9ecdce9740fdbf7ed361505c0969971eedfcd64dc39e589756d80ca70110f4.
Reruns get a fresh BOM serial/timestamp; the retained output/hash identifies the
actual verified run. Inputs and original scanner files are never rewritten.
Existing local artifacts are prerequisites; portable input retention remains a
release gate rather than an implied cold-machine capability.

All 102 scanner components, dependency entries and 12 vulnerability records are
preserved exactly as JSON values, including ratings and affected references.
The artifact adds 21 source identities, 11 vendored groups and seven compiler-
header packages, for 141 top-level components; 25 hashed source files are nested
under their vendored groups. All 22 local build/patch inputs and 21 standard VCS/
distribution references remain bound. Source revisions/actual declared versions
are kept, unknown release versions stay unknown. Runtime libc6 2.43-2ubuntu2.4
and compiler libc6-dev 2.43-2ubuntu2.7 remain separate observations.

New build-input components receive no fabricated runtime dependency edges or
scope exclusions. Composition and embedded advisory assessment are incomplete.
The inventory does not attest a runtime call graph, retained machine code,
unmodified upstream releases or vulnerability applicability. Existing CVE-2026-78408
and CVE-2026-9538 retain their higher ratings; all other findings also remain.

## Image/evidence integrity

Public runtime/compiler reviews bind all input hashes and source-lock/source-image
identities before generation. Parseable byte-modified compiler input is rejected
before any output. Inputs are bounded to 16 MiB JSON objects. Archive size/member
counts are bounded; duplicate names, wrong platform/image, metadata or layer
hash/size mismatch and duplicate BOM component IDs are rejected.

The actual exported OCI chain is:

- Index: sha256:2754ac76924ea06ecd49ed06738f5900bdee4e3c1241371bc16cd03b6fcb031a.
- linux/amd64 manifest: sha256:eb0a82f80a6667de0974f63f5cdba5aa8d0b3546bc6478c3e0983096f26b5bb1.
- Config: sha256:08f320bfe1094ec5d4d0339b02d77d421183d08a20d1814168e54652cbc54680.

All selected metadata hashes/sizes and 18 layer blob hashes are verified. Scanner
config/DiffID observations match. Docker identifies the enclosing index while
Trivy identifies the config; treating those as equal would reject the correct
image. No attestation signature or off-host trust is claimed, and unrelated
platform/attestation objects are not asserted as runtime components.

## Validation

All 93 related cases pass, including 14 new tests for metadata/layer tampering,
wrong image/platform, duplicate/unbounded archive members, malformed/oversized
JSON, unchanged scanner data, separate runtime/header versions, unknown versions,
identity mismatch and component-reference collisions. Ruff/format, strict mypy
and all 13 actual doctor/API/schema/web readiness checks pass.

Actual artifact and baseline validate against the four unmodified official
[CycloneDX 1.7 schemas](https://cyclonedx.org/schema/bom-1.7.schema.json), including
SPDX, JSF and cryptography definitions. A deliberately removed component name is
rejected. Installed Ajv 8.20.0/ajv-formats 3.0.1 validate formats; their full ASCII
URI-reference/email checks are stricter compatible subsets for actual IRI/IDN
values. No format is ignored or schema relaxed. Initial schema compilation failed
without the cryptography dependency; that failure is retained. Code lint/type
issues were corrected before the final passing run.

Validator command: `node artifacts/checkpoint94-validate-sbom.cjs artifacts/checkpoint94-reviewed-runtime-inputs.cdx.json`.
Receipts pin all four official schema byte hashes; validation/CLI-tamper/final
quality proofs are artifacts/checkpoint94-*.json. No validator dependency is
added to application manifests. The [generated review](../infra/zeek/embedded-sbom-candidate-review.json)
binds source/tests, original reviews, exact input artifacts and proof hashes.

Inspected: AGENTS/skills/state/roadmap/backlog, manifests/migrations, current
services, collector/catalog, original runtime scan and OCI export, source/runtime
reviews, installed validator code, official schema/reference, threat/privacy/
risk/test/quality/release/setup records and ADR-0020. Files changed are the new
command/tests/review and affected documentation/index; app code is unchanged.

## Open work

MG-107/064/065 still require full transitive/unknown-version advisory assessment,
retained source/package inputs and managed/off-host/fresh-machine/independent
release acceptance. This generates a standard artifact, not a complete assessed
SBOM or fresh vulnerability scan. Original scan time/database evidence remain;
all prior compiler/source/runtime advisories stay unwaived. No VEX or release
acceptance is added. The explicit incomplete composition follows the
[CycloneDX reference](https://cyclonedx.org/docs/1.7/json/).

Full browser/application/performance acceptance is not rerun for this build-
evidence change; whole-app evidence remains checkpoint79. MG-099 and every
retained P1/P2/provider/capture/remote requirement remain. Active runtime/profile/
CI/fixtures/app locks, private files, databases and user stash are preserved.
No provider call, DB reset/migration/reseed, source/image rebuild, promotion,
push/deploy or external publication. The existing continuation task remains.

Handoff verifies 639 inventory paths/483 local links, eight unchanged active
config/fixture/app-lock files, six additional unchanged source/review records
and three original patches. The 15-file changed-source secret scan retains
one verified public base-commit-ID false positive and zero unresolved secrets;
existing filters are unchanged. Private files remain ignored and user stash
b028c7e8 is preserved. This checkpoint is recorded by its containing commit.
