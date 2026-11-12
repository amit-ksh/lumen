# Zeek runtime distribution candidate

Status: runtime experiment and scoped assessment verified after ecf2943. MG-030/060/064/
065/107, TH-013 and R-029. Preserve the full [roadmap](28-implementation-roadmap.md),
[strict profile](adr/ADR-0010-strict-metadata-sensor-profile.md) and prior
[source candidate](72-minimal-zeek-source-candidate.md). No active pin change.

## Increment and acceptance

The prior source-built Debian candidate still fails its HIGH vulnerability gate.
An actual signed-repository metadata refresh confirms zero available upgrades
for its installed packages. Retain that result and the initial cap-free APT
acquisition-user failure; retry with the existing root user, without adding
container capabilities. No developer packages or services are changed.

Assess Ubuntu 26.04 LTS as a separate runtime base using the exact existing
Zeek/Broker/BinPAC binaries, scripts and licenses. Pin the public base digest,
install supported security updates without package-record deletion or forced
dependencies, retain full package provenance and compare actual binary hashes.
This is a runtime assessment, not yet a reproducible whole-source recipe.

Ubuntu publishes security updates for
[libpcap](https://ubuntu.com/security/notices/USN-8824-1) and
[c-ares](https://ubuntu.com/security/notices/USN-8951-1).
The [Debian tracker](https://security-tracker.debian.org/tracker/source-package/c-ares)
still lists vulnerable trixie c-ares, while
[upstream c-ares](https://c-ares.org/changelog.html) records additional security
changes. A different vendor severity/feed must not be treated as proof that
unreported embedded or upstream vulnerabilities are fixed.

Verify nonroot/networkless/read-only strict header/matrix replay parity and all
three startup-negative controls using the existing qualification journey.
Compare both candidates against one current pinned Trivy database; retain
unsuppressed reports and CycloneDX inventories. Any HIGH/CRITICAL finding,
embedded-component uncertainty or missing build provenance remains a release
blocker. Never execute a payload probe, arbitrary PCAP, interface, provider call
or production traffic. Existing review gates and all retained P1/P2 work remain.

## Actual results

Build 21287 exits 0. Ubuntu 26.04 index digest
sha256:065aa8626841f16057b78b027b464cd59c4fac36c204c72dcbf48d66f5fa8a96,
linux/amd64 manifest 0d5255be. Candidate
sha256:dd5341878d1d46141953d8d9b84ccd05e9c2f52dde35596e0bdd214408eb1e41
contains 96 OS packages. Actual signed package installation and dpkg audit pass;
no dependency override, package-record deletion or host installation is used.
Exact installed versions, image config/layers and artifact hashes are generated
in the [review](../infra/zeek/ubuntu-runtime-candidate-review.json).
The public base also introduces Pebble and detected Go modules; these are
included in the scanner inventory rather than omitted as irrelevant.

Qualification 59679 exits 0: all three Zeek/Broker/BinPAC hashes equal the previous
qualified binaries; version 9.0.1, resolved shared links, absent Node/Python/
compiler executables and truthful disabled-Spicy metadata pass. GCC runtime
metadata packages are allowed by exact gcc-N-base naming, not mistaken for
compiler executables. Four header/matrix replays match committed semantic fields
and stable fingerprints across fresh UIDs. All 11 analyzers retain the allowlist;
all three no-input startup negatives reject broadened settings. The fixed
generated PCAP inputs are removed by the existing cleanup path.

Offline paired scanner 47754 exits 0 because all assessments finish. Both images
use Trivy 0.76.1 and the identical verified DB snapshot from checkpoint72:
UpdatedAt 2026-11-12T07:01:33.828310435Z,
sha256:e79569457479d18baa1ea27f21c5ccab9cf543a211c459ee7bdace2e3c52539f.
The snapshot is checked current before use, copied without changing its content
and checked after every scan. No network or provider key enters the scanner.

| Subject | Selected HIGH | Selected CRITICAL | Scanner exit |
|---|---:|---:|---:|
| Prior Debian source candidate |54|0|1|
| Ubuntu runtime experiment |0|0|0|

These are Trivy's distribution-selected severity results, not proof of zero
vulnerabilities. CycloneDX 1.7 completes with 109 components and 13 all-severity
vulnerability records: 96 OS packages, Pebble and detected Go modules. Embedded
Zeek/Broker C/C++ dependencies remain outside this scanner inventory.
Four CVEs retain HIGH ratings from other vendors across 11 affected component
entries: CVE-2026-6244 and CVE-2026-6554 in libpcap, CVE-2026-78408 in eight
util-linux components and CVE-2026-9538 in Perl. Ubuntu classifies them MEDIUM;
this is not remediation or a release waiver. Official Ubuntu records still list
[libpcap6554](https://ubuntu.com/security/CVE-2026-6554),
[libpcap6244](https://ubuntu.com/security/CVE-2026-6244) and
[util-linux78408](https://ubuntu.com/security/CVE-2026-78408) as vulnerable.
Do not promote this candidate from the zero-HIGH exit code alone.

Durable artifacts: checkpoint76-runtime-build.log/proof.json,
checkpoint76-runtime-qualification.json,
zeek-ubuntu-parity-04f0e236639b4e48b6c34ceaf2b02ebc/proof.json and paired reports
under zeek-security-scan-6387c925c020454bacd747c7c9792e04. Initial evidence
generation compares a raw DB hash against the earlier algorithm-prefixed value
and fails its assertion. Match the existing sha256: representation and rerun;
all actual content hashes match. Preserve this diagnostic and both APT attempts.
The first full source scan flags the public passwd package version as a secret
keyword when it is used as a JSON key. Regenerate the inventory as explicit
package/version records, assert all 96 names/versions are identical and retain
the original diagnostic. The regenerated review alone scans with zero findings;
no detector/filter/exclusion or package inventory entry is removed.

## Remaining acceptance

MG-107/064/065 still require actual remediation/triage of the remaining findings,
review of upstream c-ares 1.34.9 advisory coverage, the embedded graph and SQLite
compiler warning, full source/binary SBOM and a locked maintained build recipe.
The successful experiment is not a supported installation route. Active
runtime/profile/CI/fixture/lock pins, application code and schema are unchanged.
Payload/live/independent/remote CI/managed recovery and every retained P1/P2
commitment remain open. External AI stays hard-off. No complete sprint, release
or application-completion claim is made.

Existing strict profile/output/owned-cleanup and secret-filter tests pass:
10 in 0.21s. Doctor --services passes all 13 environment/API-ready/web checks.
Application code is unchanged; full backend/browser/build/dependency audits and
remote CI are not rerun for this image-only experiment.

Full source-secret scan passes 556 text files with zero findings after the
inventory regeneration. Ruff check . and format --check . pass, with 366 files
reported formatted. Final handoff verifies 271 local document links, 562 inventory
paths, eight unchanged active config/fixture/lock files, three prior patch hashes
and 12 absent owned containers. Ten final edited documents/review scan with zero
findings. The first handoff assertion counts the full allowed/disabled analyzer
inventory as though it contained only allowed entries. Correct the assertion to
the exact 11-analyzer allowed set plus all disabled states; the actual inventory
and all qualification results remain unchanged.
