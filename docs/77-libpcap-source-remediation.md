# Libpcap source remediation

Status: fixed-source build and scoped runtime acceptance verified after fa44c96.
MG-030/060/064/065/107,
TH-013 and R-029; retain the full [roadmap](28-implementation-roadmap.md) and
[distribution assessment](76-zeek-runtime-distribution-candidate.md).

## Increment and acceptance

Fix the actual runtime dependency rather than relying on different vendor
severity labels. Upstream [libpcap 1.10.7 changes](https://github.com/the-tcpdump-group/libpcap/blob/libpcap-1.10.7/CHANGES)
include fixes for CVE-2026-0799/31911/31912/6244/6554. Fetch only public pinned
commit/tree metadata and hash-verified compiler text. No checkout, upstream
archive, capture/test corpus, provider credential or patient data is used.

Build with the existing isolated compiler image. Preserve Linux packet/offline
capture support and the ABI required by the qualified Zeek binaries. Optional
D-Bus/USB/RDMA/remote capture backends do not implement any current MediGuard
feature; assess their actual linked dependencies without breaking package
integrity or changing live-capture authorization. Do not remove vulnerable
package records or claim unsupported native/live behavior.

Use the original exact Zeek/Broker/BinPAC binaries and strict profile. Verify
actual shared-library identity, bounded synthetic fixed-library API checks,
four header/matrix replays, fresh-UID equivalence and three startup negatives.
Any unsafe-input regression runs only against the fixed library in an owned
networkless constrained container, with header-only synthetic bytes and no
device/interface access. Retain scanner/SBOM findings for any old component
that remains installed. Runtime promotion needs full source/package provenance,
component/security review and the existing independent release gates.

## Actual results

Public tag resolves to commit 1926f4163e4eef978c71fde28a3f6d51fff183a8.
Advertised protocol-v2 blob:none fetch contains one commit, 15 trees and zero
blobs across 327 path entries. Credential helpers/global/system Git config are
disabled; no checkout or capture bytes are fetched. Downloaded 215 UTF-8 compiler
text files, 2,776,489 bytes, each bounded and verified against its Git blob hash.
No upstream test/capture directory or archive is downloaded. A local tar contains
only those verified files with checked paths/modes, not upstream archive content.

The first offline build 31740 exits 1 because upstream CMake unconditionally
adds the deliberately excluded testprogs directory. Retain that log/proof.
The corrected build adds only a BUILD_TESTING guard and Debian-compatible
SONAME 0.8, following the distribution's existing naming convention. The
[generated patch](../infra/zeek/libpcap-build.patch) changes CMake packaging only;
all upstream interpreter/security source bytes remain unchanged. Upstream
test utilities/corpora are not built; the separate bounded regression below is
required. No production assertion, profile or detection test is weakened.

Compatible build 24614 exits 0, image
sha256:0f4ae22e4f5553fae57407b004b08da245a7fb9dee694f96cb5f165776bfd0b1.
Actual ELF inspection verifies SONAME 0.8 and no D-Bus/systemd/RDMA link.
All 95 public pcap_/bpf_ exports from the original Debian library remain.
The [native regression](../tests/libpcap_regression.c) compiles with GNU11,
Wall/Wextra/Werror and enabled assertions. Current-source run 73406 exits 0:
eight invalid-program cases reject safely, a compiled Ethernet-type filter has
positive/negative controls and three public structure sizes match linux/amd64.
It uses only a 14-byte synthetic Ethernet header, no application bytes, NIC,
file capture or original vulnerable interpreter. The earlier pre-guard run
82181 also passes. The final source includes a compile-time NDEBUG rejection;
an actual syntax-only negative compile verifies that this guard cannot be
disabled silently. Hashes bind the final executed source, not the older run.

Runtime build 64031 exits 0. A normal local libpcap0.8t64 Debian package at
1.10.7-0mediguard1 installs the fixed library, upstream license and complete
verified source manifest. Dpkg audit/ldconfig pass without force options.
The old libpcap.so.1.10.6 file is absent. Apt removes four genuinely unused
dependencies: libdbus-1-3, libibverbs1, libnl-route-3-200 and libnl-3-200.
Status-aware inspection distinguishes 92 installed packages from 93 registered
records; the extra libnl-3-200 record is residual configuration only. Preserve
that accurate record rather than deleting package metadata to affect a scan.
Candidate image:
sha256:d5fb2b1a8672bb9bd647492add48a6e79820321880f8e90198ee7e250dd6c827.

Qualification 48353 exits 0. The three Zeek/Broker/BinPAC binaries retain exactly
their checkpoint76 hashes. Version, dynamic loading, disabled-Spicy truthfulness,
four strict header/matrix replays, stable fingerprints/fresh UIDs and three
startup-negative controls pass. The existing 11-analyzer allowlist is unchanged.
Fixed generated input PCAPs are removed through the existing owned cleanup.

Paired scan 87557 exits 0 after all assessments complete. Prior Ubuntu and fixed
candidate both return zero selected HIGH/CRITICAL, using identical verified
Trivy0.76.1/DB bytes from checkpoint76, UpdatedAt2026-11-12T07:01:33.828310435Z.
Candidate CycloneDX contains 105 components and 13 findings. Four CVEs retain
other-vendor HIGH ratings, including libpcap entries against the custom package
version despite the verified upstream source fixes. Retain these findings and
the source/package mismatch for component/independent review, not suppression.
Util-linux and Perl findings remain, as do c-ares advisory coverage and the
unassessed embedded C/C++ graph. A passing distribution-selected scan does not
accept this runtime for release.

The [generated review](../infra/zeek/libpcap-source-candidate-review.json) binds
the source selection/patch, current native test, exact prior/runtime images,
package statuses, parity and unsuppressed scanner/SBOM hashes. Durable logs and
proofs use checkpoint77-*; native parity is under
zeek-libpcap-parity-3e53fcac43394daf9e57a29fc37b3ffd and paired scan under
zeek-security-scan-01622563619444239c6354702aa72519 in ignored artifacts.

## Repeat the scoped native regression locally

This uses the already-built local assessed compiler image, not a supported
fresh-machine installation or promoted runtime. It mounts only the test source
read-only and builds in a disposable bounded tmpfs, with no network/capabilities:

```powershell
$pcapRegression = (Resolve-Path tests/libpcap_regression.c).Path
docker run --rm --pull never --network none --read-only --cap-drop ALL `
  --security-opt no-new-privileges --user 65532:65532 --pids-limit 64 --memory 128m `
  --tmpfs /tmp:rw,exec,nosuid,nodev,size=16m,mode=1777 `
  --mount "type=bind,source=$pcapRegression,target=/check.c,readonly" `
  --entrypoint /bin/sh mediguard-libpcap:checkpoint77-abi -c `
  'cc -std=gnu11 -Wall -Wextra -Werror -O2 -I/opt/pcap/include /check.c -L/opt/pcap/lib -Wl,-rpath,/opt/pcap/lib -lpcap -o /tmp/check && /tmp/check'
```

The first execution compiles but cannot execute /tmp/check with Docker's
default tmpfs execution restriction. The maintained command explicitly permits
execution only in its disposable 16 MiB tmpfs; the corrected actual command
passes all native checks. The host/source remain read-only and capabilities
remain dropped. No host permission or application runtime setting changes.

## Repository and local service checks

Ten existing profile/output/owned-cleanup/secret-filter tests pass in 0.74s.
Ruff check . and format --check . pass; the formatter reports 367 files. Full
source scan passes 560 text files with zero findings and unchanged filters.
The first and repeated service doctor pass all ten foundation/tool checks but
fail API live/ready and web. The developer PostgreSQL retains its original
identity, healthy state, schema0018 and 51 public tables. The original disposable
test container is stopped; it is left untouched because this image-only gate
does not require it. It must be started normally for the next DB integration gate.

The existing safe service launcher is prepared, but its listener guard stops
before any process starts because port3000 has an existing owner. A redacted
five-parent process-chain check does not identify MediGuard in that owner.
Do not terminate/reconfigure an unverified process or claim service recovery.
No reset, recreation, migration, reseed or duplicate launch occurs. A separate
MG-002/099 environment increment must resolve local service origins/port use and
verify actual MediGuard readiness. No new user authorization is needed for
routine non-destructive environment work; this is not an external feature gate.
Direct final HTTP checks show an API connection error and HTTP200 at port3000
with no MediGuard title. Do not count that page as application readiness.
Final handoff verifies all 215 compiler-file hashes, final native-test/patch/
package/parity/scanner provenance, 280 local document links, 566 inventory paths,
eight unchanged active config/fixture/lock files and three prior Zeek patches.
All ten named scan/parity containers are absent. Twelve final changed files
scan with zero findings, and the maintained PowerShell example parses and passes
its actual execution. Service failure remains explicit rather than waived.
Staged whitespace checking catches conventional single-space blank context in
the generated patch. Regenerate the same change as a zero-context unified diff,
retaining the original build-patch hash separately. Native git apply
--unidiff-zero in an isolated source copy produces exactly the already-compiled
CMake bytes; no runtime/source fix or test result changes.

## Remaining acceptance

MG-107/064/065 still require complete component/patch review, remaining native
dependencies/embedded findings and SQLite warning assessment, full source/binary
SBOM and a locked source-to-runtime recipe with this regression in its required
build gate. This standalone local experiment is not yet wired into remote CI.
Active runtime/profile/CI/fixture/lock pins, app/schema and external AI remain
unchanged. The full release, native/live/payload/independent/managed recovery
and retained P1/P2 commitments remain required. No sprint or application is
declared complete.
