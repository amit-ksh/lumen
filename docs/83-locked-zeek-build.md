# 83 - Locked Zeek compiler foundation

Issues: MG-107, MG-064, MG-065. Extends [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md)
and [checkpoint82](82-util-linux-runtime-assessment.md). Functional compiler
checks pass locally; the compiler security gate fails. It is an unactivated
remediation candidate, not an accepted release compiler.

The prototype compiler inherits the complete prebuilt Zeek image and resolves
mutable APT inputs. The maintained recipe instead uses plain Debian trixie-slim
at a72b4433, 136 signed-index-derived archives (137,604,280 bytes), and exact
SHA256 checks. Three authenticated InRelease records and all downloaded archive
hashes bind the generated lock. Snapshot SHA1 URLs locate files; SHA256 from the
authenticated package metadata verifies their contents. The lock records all
213 resulting package versions/architectures, including the base packages.

BuildKit fetches these fixed archives through its checksum-verifying ADD
instruction. Installation and compiler execution use RUN --network=none. The
archive stage is mounted read-only during installation, without carrying package
archives into the compiler image. A dedicated context allowlist admits only the
lock, generated checksum/inventory files and maintained smoke source. No previous
Zeek/Broker/Spicy/c-ares/libpcap binaries or development headers are inherited.

These commands describe the candidate at commit 7673356. Use an isolated checkout
of that commit for historical reproduction; the current recipe can advance.
Do not adopt this candidate for release builds while its security gate fails.

```powershell
.venv/Scripts/python.exe scripts/generate_zeek_builder.py --check
docker build --network none --platform linux/amd64 --file infra/zeek/Dockerfile.builder --tag mediguard-zeek-builder:checkpoint83-locked infra/zeek
.venv/Scripts/python.exe -m pytest tests/test_zeek_builder.py tests/test_zeek_profile.py -q
```

Edit the maintained template/source and regenerate using the same Python command
without --check. Do not manually edit the generated recipe, lock or inventories.
A dependency update needs a new actual signed-index resolution and archive review,
followed by regeneration and build qualification. First-use downloads require
registry/Snapshot availability; offline RUN does not mean offline acquisition.
This proves locked inputs/package consistency, not bit-for-bit OCI reproducibility.
See [Docker's ADD checksum contract](https://docs.docker.com/reference/dockerfile/#add---checksum)
and [Debian Snapshot](https://snapshot.debian.org/).

## Actual local evidence

Initial 79834 verifies all archives but APT --no-download cannot install the local
file set and reports a nonabsolute internal pathname. Retain that failure. Normal
local-file acquisition inside the network-disabled RUN succeeds in 56770, with
exact 213-package equality. Final checked build 74697 exits zero and produces
sha256:d73898bcf073e9c2966d56fe06cdc56eaad5b45daf5c0a6219ed459a720a39e6.
No unpinned package resolver or fallback is added to the maintained build.

The maintained smoke source compiles/runs as C11 and C++20 with fatal warnings,
FORTIFY3, stack protection, PIE/RELRO/BIND_NOW and nonexecuting stacks. Actual
OpenSSL/zlib/zstd calls and C++20 span/ranges execute. NDEBUG is rejected at
compilation. A deliberately incorrect archive checksum is rejected by BuildKit
with the expected actual archive hash; the negative build exits one as required.

Fresh-container qualification verifies installed lock/source hashes, actual dpkg
inventory and empty audit, both native programs/hardening, NDEBUG rejection and
absence of inherited Zeek/Broker/c-ares/libpcap development files. The initial
fresh probe cannot execute in Docker's default nonexecuting tmpfs. Its retained
failure leads to explicit exec on the private 32 MiB compiler scratch mount;
network/capability/privilege/host boundaries stay unchanged. The final non-root
65532, read-only, network-none container exits zero without stderr.

Observed compiler tools: GCC/G++14.2.0, CMake3.31.6, Ninja1.12.1, Python3.13.5.
These are compiler-image tools, separate from the pinned Windows app environment.
The archived [review](../infra/zeek/builder-debian-candidate-review.json) binds actual
input, image and proof hashes. Local checkpoint83-* proofs/logs retain both failed
and final observations. Ruff check/format and strict mypy pass. Fourteen builder,
negative and drift cases plus eight existing profile cases pass: 22 total.

## Security gate: failed

The same e7956945 vulnerability database and pinned Trivy 0.76.1 scan the actual
plain base and compiler archives. Base: 48 HIGH/zero CRITICAL. Compiler: 172 HIGH/
one CRITICAL across 72 unique CVEs. Full CycloneDX 1.7 contains 214 components and 640
findings. No analyzer, severity, source or finding is removed to obtain a pass.
These are compiler findings, distinct from the prior runtime candidate's reports.

Initial archive export requires explicitly pulling the pinned base, because the
BuildKit cache is not a saved Docker image. The first compiler scan cannot produce
a report without Trivy's Java index; no vulnerability success is inferred. The
index's 998,935,932-byte compressed artifact exceeds the downloader's 1 GiB scratch
through duplicate staging copies. A private artifact scratch mount with an 8 GiB
per-file bound and verified free space permits acquisition. The fixed 1,578,393,600-
byte Java index hashes 751b0549 and is unchanged across the resumed network-none
compiler/SBOM scans. Initial failure logs and the existing base report are retained.
All final scan stages complete; vulnerability exits 1 are actual failed gates.

The critical libxml2 CVE-2026-6653 affects the installed effective 2.9.14 source;
Debian's tracker also marks this trixie version vulnerable. Debian assigns a lower
urgency; that does not waive the recorded scanner result. A version label that
begins 2.12.7 still embeds the older source here. See the [primary advisory](https://security-tracker.debian.org/tracker/CVE-2026-6653).
Next MG-107: qualify a supported compiler base/package graph with newer fixed
components, retaining these reports and comparing complete findings. Do not mix
unstable distribution packages into this graph or promote it by changing ratings.
Then finish the maintained source/runtime build and component assessment.

Artifacts: zeek-security-scan-8a39a7cc6ad748c299ce6e6b285cdd0a; final driver 63757
exits zero after recording base/compiler security failures and the full SBOM. The
generated review binds scanner/DB/Java-index/report hashes. This is not a complete
compiled embedded-component SBOM. Separately, all 4113 cached source inputs
(35,637,390 bytes) reverify SHA256/Git object identity. Their 15 modules and five
excluded sample/Docker aliases are recorded in checkpoint83-next-source-inventory;
no new archive or capture is acquired for that inventory. Source scan 588 text
files and final changed-source scan 21 files have zero findings. Public hash
representations are generated from verified report bytes; scanner filters are
unchanged. All 13 developer doctor/service checks pass.

## Remaining acceptance

Remediate compiler security first. Move verified compiler-text selections and
maintained patches into locked inputs, rebuild the full candidate, and inventory
actual compiled embedded components. Source downloads must preserve the closed
selection: no upstream
packet fixtures, test corpora, arbitrary capture input or clinical traffic.
Retain publisher archives/manifests and license information where applicable.

Full verification still requires the locked source selection and complete build,
all component native regressions, strict header parity/startup negatives, actual
installed runtime provenance and full component/security assessment. The active
runtime/profile/CI pins and all existing payload/live/release gates remain open
until their own acceptance. This increment changes build tooling only; application
acceptance remains [checkpoint79](79-current-acceptance-refresh.md). Every retained
P1/P2 commitment in the [roadmap](28-implementation-roadmap.md) remains required.
