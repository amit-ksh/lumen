# 90 - Locked runtime packaging and strict parity

Issues: MG-107/064/065; [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md).
After 4b5b335. This completes maintained runtime packaging and scoped acceptance
from the qualified source. The candidate remains inactive. Compiled embedded
component inventory, advisory dispositions, artifact retention and release gates
remain open; whole-app acceptance remains checkpoint79.

## Inputs and maintained implementation

The recipe pins both the Ubuntu base and qualified source image by digest.
Eight actual archives total 6,122,150 bytes and match SHA256 values in the
APT-authenticated package metadata. The OS set is exactly 89 packages, with
util-linux version 2.41.3-3ubuntu2.2+mediguard2 after local repackaging. Generator
scripts reuse the existing archive renderer and its validation. No dependency,
application schema or private configuration is added or changed.

The first Snapshot APT attempt fails TLS verification and is retained. Normal
signed Ubuntu archive resolution then succeeds with all authentication checks
left enabled. The maintained build subsequently retrieves every checksum-pinned
Snapshot HTTPS archive successfully through BuildKit. The lock records its
initial acquisition stage; actual successful retrieval is bound by the build
proof. [Canonical's Snapshot documentation](https://snapshot.ubuntu.com/) explains
the timestamp format and limited retention promise. No permanent availability
or bit-identical OCI reproduction is claimed.

Every RUN uses network none; first archive acquisition still needs network.
The Dockerfile-specific context allowlist includes only named public build
inputs. It excludes private environments, credentials, generated data and other
repository files. The source image is currently local; durable export/retention
and fresh-machine import/rebuild are still required MG-065 work. Do not substitute
an unverified image for its locked digest.

## Package preservation and actual corrections

The repackager changes only nsenter and unshare from the original authenticated
util-linux archive, preserves every other original payload byte and mode, adds
three source-review/patch documents and regenerates package checksums. Source
binaries are already qualified; packaging performs no compiler or device action.
The local package uses the fixed Snapshot SOURCE_DATE_EPOCH.

The first build catches missing documentation/man pages because the base image
excludes them during installation. Empty verification output is required, beyond
the dpkg exit code. Package-specific inclusion options retain the original
util-linux documentation, and the final dpkg audit/verification are empty.
The failure and diagnostic trace remain preserved. No finding is filtered out.

A broad prefix copy initially retains BinPAC/bifcl generators, paraglob-test and
a static archive. An actual presence probe catches this gap in the first native-
toolchain-only absence check. The final recipe copies Zeek, zeek-cut, the needed
shared library and script/share tree; build generators, test executable, static
archive and Zeek headers are omitted. All retained MediGuard features remain.

## Final image and observed acceptance

Final image: sha256:2754ac76924ea06ecd49ed06738f5900bdee4e3c1241371bc16cd03b6fcb031a.
Tag: mediguard-zeek:checkpoint90-locked-minimal. Ten fresh non-root/read-only/
network-none checks verify Zeek 9.0.1, build metadata, library closure, exact OS
manifest, empty package verification, expanded tool absence, helper versions,
package preservation and 38 selected source license files. Eight copied binary/
library hashes match the qualified source. No compiler/Node/Python execution
or source build generators are available in the final image.

Seven fresh existing native/core probes pass in 16 MiB private scratch: libpcap,
c-ares, CAF, Broker SQLite, trapped nsenter descriptor operations, BinPAC release
regression and core SQLite 3.54.1 source/options. Test binaries are hash-verified
from the qualified source and mounted read-only for the probes, not bundled.
Core SQLite's expected termination-signal stderr is retained. ASan qualification
belongs to source checkpoint89; it is not claimed for the packaged runtime.
No actual namespace, credential, control, DNS request or capture path is tested.

Four fresh header-only replay runs preserve committed semantic metadata and
fingerprints while runtime UIDs vary. All three no-traffic broadening controls
fail as required. Inventories remain consistent; generated PCAPs are deleted
after owned-container cleanup. Payload-sentinel and live capture remain gated.

All 65 affected Python cases, including 14 new runtime cases, Ruff/format, strict
mypy and generated drift checks pass. All 13 local doctor/tool/config/API/schema/
web checks pass. Application data, other apps and user stash are preserved.

## Security evidence and remaining work

The pinned Trivy 0.76.1 scan uses the same main/Java DBs read-only, in memory with
network none. Base and candidate selected HIGH/CRITICAL scans are both zero.
The full scanner CycloneDX SBOM still records 102 components and 12 findings.
CVE-2026-78408 (util-linux source group) and CVE-2026-9538 (perl-base) have HIGH
ratings from other sources while Ubuntu rates them medium. Both IDs, every
rating and all 12 findings remain unwaived. This is not a clean security release.
A scanner's failure to identify a compiled component does not establish its
absence or remediation. Explicit compiled embedded inventory/assessment remains.

The [generated review](../infra/zeek/runtime-source-candidate-review.json) binds
21 current inputs/21 proof-log-report files and verifies 25 historical source
inputs at 4b5b335. Actual artifacts are checkpoint90-* and the final scan directory
artifacts/zeek-security-scan-86226adcde7b4d47811489a81f48e270. All build/scan/probe
handles are terminal. Earlier failed and pre-minimization results remain.

From the repository root, with the exact qualified source image available:

```powershell
.venv/Scripts/python.exe -m scripts.generate_zeek_runtime --check
docker build --network none --platform linux/amd64 --file infra/zeek/Dockerfile.runtime --tag mediguard-zeek:checkpoint90-locked-minimal .
.venv/Scripts/python.exe -m pytest tests/test_zeek_runtime.py tests/test_zeek_builder.py tests/test_zeek_source.py tests/test_zeek_profile.py -q
```

Regenerate outputs through the maintained generator after a reviewed input or
template change. Do not edit generated Dockerfile/manifests directly. Pytest
discovery includes the new runtime cases; remote full-image builds still need
retained qualified artifacts and CI acceptance. No remote run is inferred.

Next MG-107/064/065: complete compiled embedded SBOM/advisory assessment and
source/runtime artifact retention, then independent release and full retained
acceptance. MG-099 and every retained P1/P2/provider/capture/remote/fresh-machine
commitment remain. Active runtime/profile/fixtures/CI/app locks are unchanged.
No push/deploy, active promotion, whole-sprint closure or goal-completion claim.
