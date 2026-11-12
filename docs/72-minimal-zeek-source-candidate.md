# Minimal Zeek source candidate

Status: scoped source-build, correction and assessment checkpoint verified after
283add5. Security gate failed; no release or runtime-pin change.
An approval-service usage limit initially interrupts finalization; subsequent
normal review succeeds. The missing-handle source scan is not counted. Final
durable scan47804 exits0:549 text files, zero findings. Regenerate zero-context
patches to avoid blank context-line whitespace; actual git apply --unidiff-zero
checks/applications on owned pinned source copies reproduce all three exact
build hashes. No scanner exclusions or approval bypass is introduced.
Issues: MG-030/060/064/065/107, TH-013 and R-029.
[Strict profile](adr/ADR-0020-pinned-offline-zeek-profile.md),
[previous image assessment](67-zeek-security-update-candidate.md),
[source preparation](71-inflight-api-recovery-and-local-handoff.md),
[roadmap](28-implementation-roadmap.md) and AGENTS.md remain authoritative.

## Scope and gates

Build a separate Zeek 9.0.1 candidate at exact upstream commit
d6ac56cdb31f3e643d88eb5c7421a31df7d3a520. Remove unused JavaScript support from
the build, preserving the agentless synthetic metadata profile and every app
feature commitment. Do not alter the active runtime, fixture or CI pins.
Do not fetch upstream captures, corpora, test data or full source archives.
Do not retry the rejected payload probe or enable capture/provider features.

Verify selected compiler inputs against exact Git blob hashes, build offline,
inspect actual ELF links/component versions, construct a clean runtime, then run
the existing four header/matrix replays and three startup negatives. Require
actual provenance, all-component inventory/SBOM and an unsuppressed same-database
security assessment before acceptance. An image without Node is not sufficient.
Builder package versions also need locking before a maintained reproducible
recipe can be qualified. No production source or schema change is planned.

## Actual source and configure progress

- Recheck Git: clean at 283add5; all 13 toolchain/service doctor checks pass.
  Existing databases, API, worker, web, credentials and volumes are preserved.
- Main compiler selection adds the exact required ci/collect-repo-info.py:
  2249 text files, 24,069,384 bytes. Checkpoint 71's original 2248-file manifest
  is restored byte-for-byte against its recorded SHA256; current build inputs use
  the separate core-source-build-proof.json. No earlier source evidence is erased.
- The first dependency selection covers 683 text files across 13 pinned modules,
  6,487,119 bytes, including the required UDP plugin BIF/scripts. Preserve the
  preceding selection-bound/cache-race and missing-BIF failures. Deduplicate
  concurrent acquisition by Git blob ID, keep cached objects immutable, and
  retain bounds, UTF-8/no-NUL and Git object hash checks.
- Tar only verified text/modes and two resolving main symlinks. Omit five aliases
  into excluded sample/test/docker inputs. Guard only the root upstream testing
  installation, preserving a before/after diff/hash. Generate truthful subset
  provenance through the collector's supported repo-info.json fallback.
- Prototype toolchain builds from the original immutable public image, adding
  signed Debian compiler packages. No host tool installation or app context.
  Toolchain image 9e1cd59e; exact package output is retained in the image.
  A raw image-ID FROM mistake fails before configure and remains recorded;
  verify the unique local tag against its image ID before use.
- Offline configure succeeds after adding the required collector/fallback.
  JavaScript OFF, Spicy disabled, unit/fuzz/BTest installation disabled. Record
  that BUILD_TESTING and DISABLE_PYTHON_BINDINGS are unused in this external-Broker
  configuration; do not claim those unused variables enforce a build property.
- Actual offline two-job Zeek compile/staged install passes: 1178 build actions,
  compile RUN 1213.7s. Image
  sha256:da9f179ac62e9de3568e5c2629d440b428ea04729e10d0cc3aa97a26dff4ef8e;
  zeek-minimal-compile.log/proof.json. This is a builder image containing the old
  dependency stack, not an accepted minimal runtime or security result.

## Confirmed embedded dependency blocker

In a networkless/read-only/capability-free container, an exported version call
on the original libbroker.so.4 returns SQLite 3.47.1. The verified new Zeek core
amalgamation declares 3.51.3. SQLite documents a concat_ws memory-safety fix in
[3.49.1](https://sqlite.org/releaselog/3_49_1.html), affecting code introduced in
3.44.0. The reused library predates that fix. This is a component finding, not
evidence of reachability or exploitation through MediGuard. Do not hide it behind
an OS-package-only scan or accept the reused Broker binary as the final solution.

Pinned Broker 7cc7a56b0953b57ec023b1a4f1d4b9c850f318c8 exposes the supported
BROKER_EXTERNAL_SQLITE_TARGET extension. Rebuild it with its exact bundled CAF
6e045454686670f5f72c0e02167739fa8b2fa815 and the already verified 3.51.3 core
amalgamation/header. Keep thread safety and extension-loading restrictions.
Do not use the explicitly unsupported external-CAF development path.

GitHub's unauthenticated tree API returns 403 rate limit. Fetch only the CAF
commit/tree metadata using newly advertised protocol-v2 blob:none filtering,
with credential helpers/global configuration disabled and no checkout. Actual
local object inventory is one commit, 130 trees and zero blobs; 1254 path entries.
Only subsequently selected compiler files use bounded raw HTTPS/hash checks.
No provider key, GitHub credential or other-repository credential is used.

Expanded dependency selection: 15 modules, 1864 text files, 11,568,006 bytes.
Old Broker SQLite C/header, disabled bindings and test inputs are excluded.
The first Broker packaging attempt fails because that excluded directory does
not exist. Preserve zeek-broker-rebuild-missing-directory.log/json; create the
directory and supply the exact new header. The next configure exposes an exported
target error: BUILD_INTERFACE would leak the local SQLite target into Broker's
build-tree exports. Use CMake's BUILD_LOCAL_INTERFACE for this local static link;
retain both failed attempts. Corrected retry71389 exits0 after351 build actions
and567.7s. Broker image d8187a07 uses the pinned bundled CAF0.18.5 and SQLite3.51.3.

## Completed runtime correction and verification

Actual exported SQLite calls verify3.51.3, the official source ID, thread safety
and omitted extension loading. A synthetic in-memory table exercises collation,
read/write/rollback and concat_ws; invalid-column and extension queries reject.
No database file or old-version exploit is used. The pristine amalgamation's
SHA3-256 matches the published [3.51.3 release](https://sqlite.org/releaselog/3_51_3.html).
GCC emits a sqlite3ColumnSetColl -Wstringop-overread warning; preserve it as an
unresolved review item, without suppression or a claim of exploitability.

The disabled-Spicy binary incorrectly advertises spicy-plugin in --build-info.
Correct the authored provenance collector and regenerate metadata through CMake;
do not edit generated version source. Final core52be7540 contains the rebuilt
Broker; finalization36466 exits0. The separate Debian slim runtime copies only
staged Zeek/binpac/new Broker/scripts and19 verified license texts. Builder
compilers, Python, Node and old Broker bytes are not copied into runtime layers.
APT versions remain unlocked prototype inputs.

The first actual fixed-header replay fails: bare initialization unconditionally
loads Spicy-only IGMP scripts and registration errors. Retain the failure under
zeek-minimal-parity-2480de29aa494a52a1e77be943e75452. Trace init-bare to the packet
protocol loader, then guard only its IGMP load with upstream have_spicy(). This
preserves every enabled strict-profile analyzer and no application commitment is
removed. Keep original image192154ef and proof; corrected candidate is
sha256:e0f6d42f8b9ae58c149a1661396e0f9cdc7e3b6660d4dc41f318d865dbe7ecd5.

Qualification90090 exits0. Actual nonroot linux/amd64 binary reports9.0.1;
--build-info no longer advertises Spicy; dynamic links resolve without Node,
Spicy or Hilti. All three staged/runtime binary hashes match.84 OS packages
contain no Node/Python/compiler packages or executable toolchain. An initial
overbroad GCC package assertion incorrectly includes gcc-14-base runtime metadata;
correct the check and verify compiler executables are absent.

Four existing header/matrix replays match committed semantic metadata and stable
fingerprints across fresh UIDs. All11 framing/transport/CONNSIZE analyzers retain
the exact allowlist; three no-input controls reject broadened settings. Owned
containers exit and the two fixed generated PCAP inputs are removed. No payload
probe, arbitrary capture, application traffic or NIC is used. Proof:
zeek-minimal-parity-d7aa2cfa77434b1ab43f89bc758f7fd4/proof.json.

## Current unsuppressed assessment

Pinned Trivy0.76.1 refreshes the public DB for the original image. Both candidate
iterations and their SBOMs run offline against that exact DB hash and metadata:
UpdatedAt2026-11-12T07:01:33.828310435Z, SHA256
e79569457479d18baa1ea27f21c5ccab9cf543a211c459ee7bdace2e3c52539f.
No application data, credentials or Docker socket enter the scanner.

| Subject | HIGH | CRITICAL | Unique CVE IDs | Gate |
|---|---:|---:|---:|---|
| Original pinned image |221|8|115|Failed, exit1|
| Corrected source candidate |54|0|16|Failed, exit1|

Drivers65494/91062 exit0 because execution completes, not because security passes.
Every remaining finding has no fixed version in this scanner report; none is
waived. Remaining packages include c-ares, libpcap, OS SQLite, systemd/udev,
util-linux, ACL, ncurses and Perl. OS SQLite is separate from the corrected
embedded Broker/core SQLite. Do not remove package records or force dependencies
to make a scan pass.

CycloneDX1.7 generation exits0 with85 components and114 all-severity vulnerability
records. It covers the image and84 OS packages, not the embedded C/C++ graph.
Retain all15 exact source-module commits separately; this build-input inventory
is not proof that every selected file is in the binary or a complete release SBOM.
The generated [review](../infra/zeek/minimal-source-candidate-review.json) binds
image/config/layer identity, report/SBOM/DB/proof hashes, binary hashes, component
commits and the failed gate. Three exact
[source patches](../infra/zeek/minimal-source-patches/disabled-spicy-igmp.patch)
are preserved for the future maintained recipe. Full reports/cache remain in
ignored artifacts/zeek-minimal-scan-9d694ffb864842aeb5e528fa7493999f.

Existing output/profile/owned-cleanup/secret-filter tests pass:10 in0.29s.
Current toolchain/API/readiness/web doctor passes all13 checks. These are scoped
checks; earlier full backend/browser/build/capacity evidence remains historical.

The first source-secret scan flags27 public digest/commit fields in the new
generated review. Regenerate them with explicit sha256:/git-sha1: algorithm
prefixes, following the existing image-review convention. No scanner filter,
detector exclusion or file allowlist is added. Handoff audit verifies all three
patch hashes,235 changed-document links,555 inventory paths and eight unchanged
active runtime/profile/CI/fixture/lock files using configured LF normalization.

## Remaining acceptance

Continue MG-107/064/065: remediate/triage the54 high findings without self-waiver,
assess embedded components and the compiler warning, produce the full source/
binary SBOM, and lock/qualify a maintained build recipe before promotion.
Prototype acquisition/build helpers remain ignored experiments, not a supported
user installation route. MG-099 database outage/restart and native lifecycle work
can continue independently. Existing image/payload/live/remote CI/fresh-machine/
independent/managed recovery and retained P1/P2 commitments stay open. External
AI remains hard-off. No application test pass or release acceptance is inferred
from a successful compiler invocation.
