# Checkpoint93: Generated-input projects and component catalog

Scope: MG-107/064/065 and R-029, under [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md)
and the full [retained roadmap](28-implementation-roadmap.md). Extend the existing
collector, establish real image mappings/version evidence, run relevant checks
and commit. This is build provenance, not device telemetry or runtime promotion.

## Generated compiler inputs

Actual CMakeCache SOURCE_DIR/BINARY_DIR pairs map project source definitions to
locked source owners. The deepest configured binary directory owns each generated
input, so CAF, Broker, libkqueue and nested plugins retain their actual ownership.
Make's actual top_srcdir/configure.ac establishes util-linux ownership. Unknown
paths and conflicting project roots fail closed. Project metadata is hashed.
All 1,042 generated inputs map across 14 configured projects/nine source owners:

| Component | Generated inputs |
|---|---:|
| zeek-module-14 | 25 |
| zeek-module-13 | 17 |
| cares | 2 |
| pcap | 5 |
| util-upstream | 2 |
| zeek | 981 |
| zeek-module-06 | 2 |
| zeek-module-03 | 4 |
| zeek-module-10 | 4 |

This is closest configured-project ownership. It does not establish exact
per-file generator-input lineage, code retention or vulnerability applicability.
Every checkpoint92 inventory field, including headers, units, source paths,
link/dependency evidence and prior counts, equals the final current result.

## Exact source and version catalog

The [collector](../scripts/collect_zeek_compile_inputs.py) retains all 21 locked
source identities, 19 with observed compiler-source input ownership. Seventeen
have actual version declarations recorded with path, file hash, line and matched
text. Development suffixes remain; macros are decoded only by their source's
observed encoding. Exact Git/archive identities and all 22 local build/patch inputs
stay bound, so an upstream version is not an unmodified-release assertion.

| Source identity | Observed declaration |
|---|---|
| cares | 1.34.9 |
| pcap | 1.10.7 |
| sqlite | 3.54.1 |
| util-debian | 2.41.3-3ubuntu2.2 |
| util-upstream | 2.41.3 |
| zeek | 9.0.1 |
| zeek-module-00 | Unknown release version; exact source identity retained |
| zeek-module-01 | 0.7.0-8 |
| zeek-module-02 | 1.1.0 |
| zeek-module-03 | 2.6.3 |
| zeek-module-04 | Unknown release version; exact source identity retained |
| zeek-module-05 | 1.0.0 |
| zeek-module-06 | 1.2.4 |
| zeek-module-07 | 12.0.1 |
| zeek-module-08 | 0.10.0 |
| zeek-module-09 | Unknown release version; exact source identity retained |
| zeek-module-10 | 0.2.0 |
| zeek-module-11 | Unknown release version; exact source identity retained |
| zeek-module-12 | 1.15.0 |
| zeek-module-13 | 2.8.0-dev.329 |
| zeek-module-14 | 0.18.5 |

Notably Broker declares 2.8.0-dev.329, and CAF_VERSION 1805 decodes to 0.18.5
using its major/minor/patch macros. These are observed source declarations, not
guessed upstream releases or claims that local patches do not apply.

Eleven reviewed vendored input groups cover 25 canonical consumed files: BinPAC
runtime, ConvertUTF, BSD getopt/strsep, tcpdump-derived checksum, modp_numtoa,
Patricia, setsignal, FreeBSD-derived inet_ntop, doctest and jthread/stop_token.
Each retains its parent revision and actual file hashes. doctest declares 2.5.0;
the other ten groups retain an unknown release version rather than borrowing the
parent's version or equating an origin notice with a complete upstream release.
Unexpected flat Zeek third-party inputs fail closed. This catalog does not assert
that every transitive embedded code fragment has already been reviewed.

## Verification and artifacts

- Native collection on exact qualified source c885fdcb: exit zero, no stderr; network disabled, UID 65532, read-only root/mounts, no capabilities, bounded resources and no-new-privileges.
- `python -m pytest tests/test_zeek_compile_inputs.py tests/test_zeek_runtime.py tests/test_zeek_builder.py tests/test_zeek_source.py tests/test_zeek_profile.py -q`: 79 passed.
- Ruff check/format and strict mypy on the affected collector pass.
- `python scripts/doctor.py --services`: all 13 actual readiness checks pass.
- New cases cover closest/nested project ownership and rejection of lookalike sibling paths, missing/conflicting versions and preservation of development suffixes.
- The initial native expected-lite version probe rejected an incorrect project-name expression. The actual expected_lite project declaration and util-linux .tarball-version source were inspected before the final passing collection. The failed proof is retained; no validation is weakened.

Final data/proof: artifacts/checkpoint93-maintained-component-inputs.json and
artifacts/checkpoint93-maintained-component-proof.json. Discovery, failed/corrected
probe and final quality proofs remain alongside them. The [generated review](../infra/zeek/compile-input-candidate-review.json)
binds current input hashes, both byte representations, the prior Git review and
all old/new proof hashes. No generated file is edited by hand.

Inspected: AGENTS/state/roadmap/backlog, implementation/release skills, manifests/
migrations, collector/tests/source lock, actual CMake/Make manifests and consumed
version/copyright headers, privacy/threat/risk/test/quality/release/setup records
and ADR-0020. No application contract/schema or production behavior changes.

## Remaining work

Full transitive/vendored identity review, unknown-version advisory analysis and
the complete compiled embedded runtime SBOM remain MG-107/064/065. The official
[CycloneDX reference](https://cyclonedx.org/docs/1.7/json/) was consulted for the
subsequent standard-format artifact; no schema validation or complete BOM output
is claimed here. Existing OS findings must remain alongside compiled components.
All 12 runtime scanner findings/two higher-rated IDs and prior compiler/source
advisories remain unwaived. No VEX, reachability inference or release acceptance.

Retained source/package inputs, managed/off-host/fresh-machine recovery and
independent release remain. Full application/browser/performance acceptance is
not rerun for this build-evidence change; its last whole-app evidence is CP79.
MG-099 and all retained P1/P2/provider/capture/remote commitments remain. Active
runtime/profile/CI/fixtures/app locks, private files, databases and user stash are
preserved. No provider call, migration/reset/reseed, source rebuild, promotion,
push/deploy or external publication. The existing four-hour same-chat continuation
task remains enabled; it cannot reset usage limits.

Handoff verifies 635 inventory paths/469 local links, eight unchanged active
config/fixture/app-lock files and three original patches. The 15-file changed-
source secret scan retains one verified public prior-commit-ID false positive
and zero unresolved secrets with the existing filters unchanged. User stash
b028c7e8 is preserved. This checkpoint is recorded by its containing commit.
