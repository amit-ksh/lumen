# 84 - Ubuntu compiler remediation

Issues: MG-107/064/065; [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md),
[checkpoint83](83-locked-zeek-build.md). The replacement builds and passes local
functional checks. Security disposition and full source/release acceptance remain
open; this is an unactivated compiler candidate.

The maintained compiler build works, but its Debian package graph fails the
security gate. The effective old libxml2 source is still vulnerable according to
the distribution tracker. Preserve that candidate, its lock/proof hashes and all
640 findings. Do not adopt unstable distribution packages or change the scanner's
severity/source selection to hide the failure.

The replacement uses the already assessed Ubuntu 26.04 base at 065aa862.
Authenticated official APT indexes resolve 139 archives/143,956,392 bytes, all
verified against their SHA256/size records. Acquisition is frozen at Ubuntu
Snapshot 20261113T050000Z. The maintained generator accepts only this distribution,
dated Snapshot URLs and matching archive timestamps; the added negative test
rejects a different snapshot. No mutable mirror fallback is introduced.

The resolver initially assumes each requested development package has the same
concrete binary name. Actual metadata instead declares libselinux-dev provides
libselinux1-dev. The lock records the authenticated Provides relation and checks
the complete requested capability set without inventing a package. Four signed
InRelease records and every package/archive hash remain bound to the lock.

Build 2898 exits 0: all 139 Snapshot downloads match, offline installation exactly
matches 222 installed package versions/architectures, dpkg audit is empty, and no
prebuilt Zeek/Broker/Spicy/development headers are inherited. Native C11/C++20,
linked libraries and NDEBUG rejection pass. Fresh non-root/read-only/network-none
qualification additionally compiles/executes both programs and checks PIE/RELRO/
BIND_NOW/nonexecuting stacks. The real incorrect-checksum build exits 1 as expected.
Compiler image: sha256:142d6fec5888790f52b9c72e0d0e9b32a017da09be5ce2b7fdfad9ae346df427.
Observed GCC/G++ 15.2.0, CMake 4.2.3, Ninja 1.13.2, compiler Python 3.14.4. These are
compiler-image tools; the native application's Python 3.13/Node pins are unchanged.

The old [Debian review](../infra/zeek/builder-debian-candidate-review.json) is
byte-identical to commit 7673356 (SHA256 7d06faa6). Its input hashes refer to that
commit. The new [review](../infra/zeek/builder-candidate-review.json) binds current
inputs, fresh proofs, scanner/SBOM records and the historical candidate. Historical
reproduction commands in checkpoint83 explicitly refer to its isolated checkout.

From the repository root, reproduce this assessment candidate:

```powershell
.venv/Scripts/python.exe scripts/generate_zeek_builder.py --check
docker build --network none --platform linux/amd64 --file infra/zeek/Dockerfile.builder --tag mediguard-zeek-builder:checkpoint84-locked infra/zeek
.venv/Scripts/python.exe -m pytest tests/test_zeek_builder.py tests/test_zeek_profile.py -q
```

Regenerate output files after changing the maintained template or reviewed lock;
do not edit generated files directly. First acquisition still needs the registry
and Snapshot service. Snapshot retention is time-limited; there is no promise of
perpetual availability or bit-identical OCI images. Release artifact retention
remains MG-065 work. See [Canonical's Snapshot contract](https://snapshot.ubuntu.com/).

## Actual security assessment

Scan 76408 exits 0 after recording the real vulnerability gate results: plain base
zero HIGH/CRITICAL; compiler eight HIGH/zero CRITICAL. The full 235-component
CycloneDX 1.7 SBOM retains 261 findings, 82 distinct IDs with a HIGH/CRITICAL rating,
including two CRITICAL source advisories. Selected counts are not the full SBOM.
The full critical records CVE-2026-99083/99100 affect linux-libc-dev. No severity,
source, analyzer, VEX or finding is removed or waived. Changing the distribution
also changes package sets/vendor metadata; count reduction is not evidence that
every Debian finding is fixed.

Actual libxml2.so.16 reports version 21502 (2.15.2), matching the locked package;
the former libxml2 critical CVE-2026-6653 is absent from the full SBOM. No XML is
parsed by that probe. The [primary Debian advisory](https://security-tracker.debian.org/tracker/CVE-2026-6653)
identifies the older source issue and its upstream fix. This evidence addresses
that component; it does not close the compiler or runtime release gates.

All eight selected HIGH findings are assigned to linux-libc-dev 7.0.0-43.43.
Inspect the exact authenticated .deb in a non-root/read-only/network-none container:
its data archive contains 1039 headers and two documentation files, no executable
files/kernel image/modules/implementation C source; its control archive contains
only nonexecuting control/md5sums files, with no maintainer scripts. Per-file
hashes are retained in checkpoint84-kernel-header-package-proof; control and
actual libxml2 observations have separate bound proofs. These are package-content
facts, not a not-affected decision. Running-host kernel patch status is not
established; all source advisory classification and independent review remain.

The same pinned Trivy 0.76.1, main DB e7956945 and Java index 751b0549 are used for
base/compiler/SBOM. Both databases are bound read-only; Trivy's supported memory
scan cache avoids copying/mutating the prior evidence cache. Both snapshot hashes
are checked before/after, without updates or analyzer suppression. See [cache semantics](https://trivy.dev/docs/latest/configuration/cache/).
Artifacts: zeek-security-scan-9d3c6ebe8d58416cb3b2c587e78f5b79 and checkpoint84-*
resolution/build/native/negative/package/version proofs. All cited jobs terminate.

## Verification and next work

Ruff check/format, strict mypy and 23 builder/profile tests pass. Source scan 590
text files and final changed-source scan 20 files have zero findings. All 13 existing
doctor/service checks pass without DB reset, migration or seed. No whole-app,
browser or runtime-image acceptance refresh is inferred. Current app acceptance
remains [checkpoint79](79-current-acceptance-refresh.md).

CMake now differs from the prior compiler. Inspection finds older minimum-version
declarations in some selected dependency files; it proves no configure failure or
compatibility. No workaround is applied without an actual failing build. BinPAC
source is already present in tools/binpac in the verified source selection. Full
source compilation, actual dependency closure and embedded-component attribution
remain MG-107/064/065 work. Continue isolated implementation with the exact inputs;
compiler promotion requires advisory disposition/independent release acceptance.

The active application, Zeek profile/runtime/CI pins, private configuration and
developer data stay as they are. Full source rebuild, compiled embedded SBOM, all
release/independent gates and the complete [retained feature ledger](28-implementation-roadmap.md)
remain required.
