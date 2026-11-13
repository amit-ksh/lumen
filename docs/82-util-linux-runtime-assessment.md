# util-linux runtime component assessment

Status: scoped backport qualification verified after cef261f on 13 November
2026. Issues MG-030/060/064/065/107, TH-013 and R-029.
Preserve the full [roadmap](28-implementation-roadmap.md),
[previous candidate](81-embedded-sqlite-candidate.md),
[strict metadata profile](adr/ADR-0020-pinned-offline-zeek-profile.md) and all
existing release gates. No active image or feature commitment changes.

## Increment and evidence gate

Assess the retained CVE-2026-78408 finding against the actual installed package
and [upstream fix](https://github.com/util-linux/util-linux/commit/485dbb67f1b6bb18e08b1b77f4aa2373ff3a705b).
Do not infer patch status from the bare upstream version alone. Inspect package
revision/changelog and official security updates first; preserve distribution
patches. Upgrade a bounded official package set if available, with exact package
versions, normal dependency verification, binary provenance, strict header parity
and paired same-database scans. Otherwise prepare a pinned source backport with
equivalent evidence rather than suppressing the finding or forcing dependencies.

Do not execute namespace entry, cgroup migration, privilege escalation or host
process operations to reproduce this issue. Any regression must use harmless
synthetic private descriptors or permitted CLI help/version/error paths only.
Preserve all source/package findings and remaining SBOM/build/release gates.

## Package and source evidence

The checkpoint81 candidate installs util-linux 2.41.3-3ubuntu2.2, whose changelog
ends with August 2026 fixes and does not record this September fix. nsenter is
owned by util-linux. A read-only APT removal simulation warns that removal is
essential-package removal. No removal, dependency override or essential-removal
flag is used. A separate metadata-only image refreshes official indexes; APT
still offers only the installed version. This is not a fixed-version upgrade.

APT verifies signed source-index metadata. SHA256/size records authenticate the
official original source, Debian patch archive and source-control file; check the
binary package independently against signed package-index metadata. Full official
source archives are acquired, but only compiler/licensing/packaging text is
extracted. Final977 inputs include five restored build-definition/helper files,
including test Makefile fragments. No upstream test code/data is extracted or
executed. Blob-free Git metadata pins upstream2.41.3 commit
5305e6c70b274f679329b79c0e1ef5a07e9dc1a6, one commit/210 trees/zero blobs;
original compiler text agrees with that tree.

Retain26 distribution patch records, including the three unshare changes
affecting the compiled helper. Apply exact upstream
[close-on-exec patch](../infra/zeek/util-linux-cloexec.patch) from
[43ec8a89](https://github.com/util-linux/util-linux/commit/43ec8a89f6c99130727084b3496a2ffd2b4200f0)
and [follow-up close patch](../infra/zeek/util-linux-cgroup-close.patch) from
[485dbb67](https://github.com/util-linux/util-linux/commit/485dbb67f1b6bb18e08b1b77f4aa2373ff3a705b).
Actual git apply --check/application steps succeed. The follow-up closes
temporary descriptors and initializes the descriptor to -1, preserving stdin.
The initial close-on-exec change alone is not the whole fix.

Upstream context formatting first fails the staged whitespace gate. Regenerate
the maintained files as zero-context equivalents and actually check/apply each
with git apply --unidiff-zero on owned copies of the correct distribution source.
Final bytes match the compiled source exactly. Original publisher patches remain
unaltered in the source context and installed provenance, with separate original/
maintained hashes in the review. No whitespace check is disabled.

Upstream context formatting first fails the staged whitespace gate. Regenerate
the maintained files as zero-context equivalents and actually check/apply each
with git apply --unidiff-zero on owned copies of the correct distribution source.
Final bytes match the compiled source exactly. Original publisher patches remain
unaltered in the source context and installed provenance, with separate original/
maintained hashes in the review. No whitespace check is disabled.

## Compiler and native verification

First regeneration stops because generic autoreconf requests gtkdocize. Restore
five compiler metadata/helper files from the verified archive and use upstream
autogen.sh. The next build exposes false libc feature absence: Autoconf's
deliberate char-returning probes conflict with GCC builtins under global -Werror,
incorrectly reporting mempcpy/strndup/strnlen missing. Preserve actual config.log.
Run configuration probes normally, then compile actual utilities with -Werror.
All three checks succeed; no HAVE_* result is guessed or generated header
edited manually.

GCC14.2.0 builds both helpers offline with two jobs, fatal C warnings, FORTIFY3,
stack protection and PIE. ELF checks verify RELRO/BIND_NOW, non-executable stack
and no custom RPATH/RUNPATH. Preserve SELinux/gettext support. Original English
help text matches byte-for-byte:25 nsenter/32 unshare options, including the
distribution-specific owner option. Execute version/help/invalid-option paths,
not real namespace operations.

The [C regression](../tests/nsenter_fd_regression.c) compiles real nsenter source
with renamed main and controlled linker substitutions. Paths map to two private
synthetic files; the namespace descriptor is an ordinary file and setns is
substituted. Credential changes, raw syscalls, unshare, fork and real command
execution trap. Check close-on-exec, actual descriptor closure before simulated
exec, own-PID text written only to the private file and preserved stdin. Symbol
inspection confirms raw namespace/credential/process/exec symbols are absent
from unresolved imports. Actual NDEBUG compilation rejects disabled assertions.
This is source-level descriptor evidence, not a privileged exploit or real
namespace-functionality test.

Preserve initial harness failures: a fixed-source run lacks a required namespace
selection; a later version invokes atexit cleanup after simulating successful
exec. Correct the harness to model one virtual transition and terminate the
successful exec substitution after flushing, matching real process replacement.
Final same-source red fails on missing O_CLOEXEC (exit139/assert diagnostic);
green exits zero, and the final SELinux/gettext-preserving build also passes.
Earlier success lines followed by failing exits are not counted. Final C source
is sha256:66da7d74610a449d38a8cce0491c776c7a46609d15d5d5e62e4b333051f33393.

To rerun the already-built local regression:

```powershell
docker run --rm --network none --read-only --user 65534:65534 --cap-drop ALL --security-opt no-new-privileges --ulimit core=0 --pids-limit 64 --memory 128m --tmpfs /tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777 sha256:785a8db2106a7e1a08dcdbbe802e109f2545512d233b6a2413f1ca342f2da282 /nsenter-regression
```

Require exit zero and the success line. This uses the existing local compiled
image; it is not a fresh-machine installer or a real namespace operation.

## Normal packaging and a caught provenance defect

Rebuild the verified original package as2.41.3-3ubuntu2.2+mediguard1. Only the
two helpers differ among original payload entries; modes stay0755, other bytes/
symlinks are unchanged, and three provenance documents are added. Generate
package checksums, preserve dependency checks and install with APT offline.
All93 package records remain, with only util-linux changing version. Retain all
other distribution tools and shared libraries.

Initial candidate7ca7f725 loses its three new provenance documents under the
base documentation-exclusion policy. Fresh-container verification catches121
missing entries against118 in the base, despite a build-time check showing only
three aliases. Do not infer completeness from dpkg's zero exit or a build layer.
Add narrow [provenance includes](../infra/zeek/util-linux-source-provenance.cfg)
and reinstall normally. Final fresh-container checks verify all three raw byte
hashes and report the same118 excluded documentation/manual entries as the base.
There is no clean whole-package verification claim. Correct the observer's
count assumption and newline-normalized text hashing to actual path-set equality
and raw in-container SHA256.

Final candidate:
sha256:fb2d9a55043dac0c17b72bb3f8bcb5c771a4a5f1ef6670d2e6ee8981dfdd1367,
tag mediguard-zeek:checkpoint82-util-linux-provenance. Installed helper hashes
match the final tested builds. All three Zeek/Broker/BinPAC hashes remain
checkpoint81's. No active runtime/CI/fixture/lock pin changes.

## Strict metadata, scans and continuation

Four header replays, fresh-UID controls, complete unchanged analyzer inventory
with11 allowed entries and three startup negatives pass against the final
candidate. Generated captures are removed. Same-DB Trivy0.76.1 gates report zero
distribution-selected HIGH/CRITICAL for both images. Full CycloneDX1.7 retains
105 components/13 findings/four CVEs rated HIGH by other vendors: CVE-2026-6244,
CVE-2026-6554, CVE-2026-78408 and CVE-2026-9538. The source backport does not
change version matching or waive findings. Source/package/full embedded SBOM
and independent release assessment remain required.

The [generated review](../infra/zeek/util-linux-source-candidate-review.json)
binds publisher inputs, patch/native/compiler/source/binary identities, package/
provenance checks, strict proofs and complete scanner report hashes. Regenerate
it from actual evidence, never edit manually. Local artifacts retain
checkpoint82-* logs/proofs, source context util-linux-source-
5244d96de17e4384abcbfa74ab925a62, final parity zeek-util-linux-provenance-
parity-09aa7ddccbf84a9b9fbb0577db978cdc and scan
zeek-security-scan-b5d5fa0a8fb04214976688254c246b09.

Actual commands include acquisition/build/red-green/normal-package/fresh-
container CLI/provenance/strict-qualification/paired-scan drivers. The existing
pytest tests/test_zeek_profile.py -q passes8 cases in0.34s; doctor --services
passes all13 checks. No developer DB reset/migration/seed, application change,
real capture, host namespace, cgroup migration, clinical action, external AI,
push or deploy occurs. Full application-wide tests/build remain checkpoint79
evidence rather than newly claimed results.

Next MG-107/064/065: complete embedded SBOM, maintained locked source recipe,
remaining component/compiler assessment and remote/fresh-machine/independent
release acceptance. Native whitebox checks do not establish full namespace or
appliance support. MG-099 and every retained P1/P2 feature remain required.
The full application goal stays active.
