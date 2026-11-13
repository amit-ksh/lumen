# Checkpoint92: Compiler-header provenance

Scope: MG-107/064/065 and R-029, under [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md)
and the [retained roadmap](28-implementation-roadmap.md). Extend the existing
collector, reject incomplete provenance, execute against the qualified image,
then run affected checks and commit. This is build evidence, not device telemetry.

## Observed attribution

The maintained [collector](../scripts/collect_zeek_compile_inputs.py) queries actual
`dpkg-query -S` owners for every observed system header, then records each binary
package version and source package/version with `dpkg-query -W`. All 845 headers
have exactly one owner. Missing, malformed, ambiguous, duplicate or unexpected
results are rejected. No package repository, provider or network is contacted.

| Binary package | Binary/source version | Headers |
|---|---|---:|
| libc6-dev:amd64 | 2.43-2ubuntu2.7 | 293 |
| libgcc-15-dev:amd64 | 15.2.0-16ubuntu1 | 123 |
| libselinux-dev:amd64 | 3.9-4build1 | 1 |
| libssl-dev:amd64 | 3.5.5-1ubuntu3.7 | 76 |
| libstdc++-15-dev:amd64 | 15.2.0-16ubuntu1 | 278 |
| linux-libc-dev:amd64 | 7.0.0-43.43 | 72 |
| zlib1g-dev:amd64 | 1:1.3.dfsg+really1.3.1-1ubuntu3.2 | 2 |

Source identities are glibc, gcc-15 (both compiler header packages), libselinux,
openssl, linux and zlib. The generated review preserves exact source versions.
Linux headers here establish compiler input provenance, not a running kernel
version or a not-affected disposition for prior kernel-source findings.

The 86 installed project headers are matched against actual locked-source bytes
and observed generated inputs: 84 source matches and two generated matches.
Broker's config.hh equals /build/broker/broker/libbroker/broker/config.hh;
c-ares ares_build.h equals /build/cares/ares_build.h. Matching paths and hashes
are retained. Identical content can have multiple candidate origins; all are
preserved rather than asserting unique provenance. An unmatched header aborts.

Actual collection on the exact source image c885fdcb exits zero with no stderr,
network disabled, read-only root/mounts, UID 65532, no capabilities, resource
bounds and no-new-privileges. Every original checkpoint91 inventory field equals
the prior result: 1,379 compilation units, 4,337 inputs and 19 source identities.
This checkpoint adds attribution; it does not rebuild or activate a runtime.

## Verification and evidence

- `python -m pytest tests/test_zeek_compile_inputs.py tests/test_zeek_runtime.py tests/test_zeek_builder.py tests/test_zeek_source.py tests/test_zeek_profile.py -q`: 75 passed, including eight new provenance cases.
- Ruff check/format and strict mypy on the affected collector pass.
- `python scripts/doctor.py --services`: all 13 actual readiness checks pass.
- New edge cases preserve ambiguous identical-content source candidates and reject unmatched installed headers. Ownership negatives cover missing, diagnostics, unexpected paths, multiple owners and duplicate output.
- Initial additional-test import ordering failed Ruff; automatic sorting corrected it before the final passing checks. No test or filter was weakened.

Proof/data: artifacts/checkpoint92-maintained-header-proof.json and
artifacts/checkpoint92-maintained-header-inputs.json. Discovery and final quality
proofs are retained alongside them. The [generated review](../infra/zeek/compile-input-candidate-review.json)
binds current input hashes, observed/canonical-LF forms, prior review Git identity
and all old/new proofs. Historical images, source locks, fixture bytes, findings
and image-loader evidence remain unchanged. No generated file is edited by hand.

Inspected: AGENTS/state/roadmap/backlog, project skills, manifests/migrations,
collector/tests, source lock, qualified-image package/build manifests, previous
compile/review/quality proofs, privacy/threat/test/quality docs and ADR-0011/0020.
No application route, contract, DB schema or clinical/device behavior changes.

## Remaining gates

Package ownership does not prove pristine package bytes, runtime embedding,
reachability or vulnerability applicability. Generated input and finer vendored
component/version attribution, complete compiled embedded SBOM/all advisory
assessment, retained source/package inputs, managed/off-host/fresh-machine recovery
and independent release remain MG-107/064/065. All 12 runtime scanner findings,
two higher-rated IDs and prior compiler/source advisories stay unwaived. No VEX,
release acceptance or full sprint closure is claimed.

Full browser/application/performance acceptance is not rerun for this build-
evidence change; its last whole-app evidence remains checkpoint79. MG-099 and all
retained P1/P2/provider/capture/remote commitments remain. Active runtime/profile/
CI/fixtures/app locks, private configuration, databases and user stash are preserved.
No provider call, reset/reseed, source rebuild, push/deploy or external publication.
The existing four-hour same-chat continuation task remains enabled; app/usage
availability is required and it cannot reset limits or detect exact resets.

Handoff verifies 634 repository inventory paths/455 local document links, eight
unchanged active config/fixture/app-lock files and three original patch hashes.
The 15-file changed-source secret scan retains one finding classified by actual
Git evidence as the public prior checkpoint commit ID; zero unresolved secrets.
Existing filters are unchanged. User stash b028c7e8 remains intact.
