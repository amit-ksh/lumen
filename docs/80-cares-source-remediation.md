# Source-remediated c-ares runtime candidate

Status: scoped source-candidate qualification verified during checkpoint79;
maintained review/patch/native regression published after77899f9. Issues MG-030/060/064/065/107, TH-013 and R-029. Preserve
[strict metadata policy](adr/ADR-0010-strict-metadata-sensor-profile.md),
[runtime qualification](adr/ADR-0020-pinned-offline-zeek-profile.md),
[prior libpcap candidate](77-libpcap-source-remediation.md) and the full
[roadmap](28-implementation-roadmap.md). No release or whole-sprint claim.

## Increment and source provenance

Replace the unactivated candidate's c-ares1.34.6-1ubuntu0.2 with pinned upstream
1.34.9, whose [release notes](https://c-ares.org/changelog.html) describe eleven
new security advisories. Earlier source notes include four additional advisories;
these are separate release groups, not eleven total references. The initial
review-count assertion catches that difference before any review is published.

Public Git protocol-v2 blob-free metadata pins commit
bc91829cce983a35ec01f5dbc05465858a3df469: one commit,26 trees,zero blobs and561
paths. Credential helpers/system/global Git configuration are disabled. Acquire
only317 hash-checked UTF-8 compiler/license/API-documentation files,1,961,961
bytes. No upstream test/capture/corpus/archive is downloaded. Construct the
local source archive from those verified files. An earlier160-file selection
omits Makefile.inc and install-time documentation; inspection corrects that
before compilation. A retained old proof filename stops the later write through
its overwrite guard; verify all completed files and archive members against Git
blob/SHA256 identities and write the separate complete proof without redownload.

## Reproduced compiler failure and bounded correction

Initial offline build65138 exits1 with warnings fatal: GCC reports a sixteen-byte
copy into possible smaller fields in ares_dns_rr_set_addr6. Source review traces
the generic pointer switch and separate datatype mapping. Only ARES_RR_AAAA_ADDR
maps to the IPv6 datatype. Replace that one setter's indirect datatype guard
with the equivalent explicit key comparison, retaining null/record-type checks,
copy size and every parser. Do not suppress the warning or relax optimization.

Typed build43077 exits0 with the same pinned toolchain9e1cd59e, Release settings,
two compiler jobs, thread safety/symbol hiding enabled and warnings still fatal.
Build image bc58a8dedef7b59a56385d5632d14d3e12ea8e8c61d499dc71c92961d6673fce.
The zero-context [patch](../infra/zeek/cares-typed-key.patch) records the exact
before/after bytes and must apply using git apply --unidiff-zero.

## Native and normally packaged runtime evidence

The [native regression](../tests/cares_regression.c) preserves all308 prior
ares_ exports, with311 current exports and SONAME libcares.so.2. Version/numeric
address/IPv6 prefix rejection/thread-safety checks and32 duplicate/save/destroy
channel cycles pass. Enumerate all65,536 record-type values and their published
field-key tables: the old datatype predicate equals the explicit IPv6 key guard
for every published key, with exactly one positive. No DNS record, query,
wire-message parsing or network lookup is created by this harness. Actual NDEBUG
compilation is rejected by its assertion guard.

Final native image ba93695257ae575a30e7c664b56d7b188ba4ac0458f4e6f4314e9918c9c7d131
and source hash4bb5a5d350434e2761d0be83e81c5ae46b0472d4febea32b2c4fabac24bdf058
bind the final test, rather than its earlier narrower version. The final test
also passes against the normally packaged Ubuntu runtime in a disposable probe
image a8f16b6d. Probes use no network, read-only filesystem, nonroot user, no
capabilities or new privileges and bounded memory/PIDs. Actual library hashes
match between the built and packaged copies. ELF requirements reach GLIBC_2.38,
which supplies the package's libc minimum.

Ordinary offline apt installation upgrades exactly libcares2 to
1.34.9-0mediguard1, with no forced dependencies or unrelated removals. Package
copyright/licenses, original source manifest and exact patch manifest accompany
the library. Candidate8a6b5b3abd42b79043e4e198558bd4674dac0f1e8c90010d73b7e059e6ca5e00
retains92 installed packages and one residual libnl configuration record. It
does not replace an active runtime/CI/fixture pin.

## Qualification and security assessment

Qualification61500 exits0. Exact Zeek/Broker/BinPAC hashes remain unchanged;
all four existing strict header/matrix replays and three startup rejection
controls pass with the same11-analyzer allowlist. Constructed header inputs are
removed. No DNS wire input or previously rejected payload sentinel is attempted.

Paired scanner28447 exits0 using pinned Trivy0.76.1 and the same current database
SHA256e79569457479d18baa1ea27f21c5ccab9cf543a211c459ee7bdace2e3c52539f,
updated12 November2026 at07:01UTC. Both distribution-selected HIGH/CRITICAL gates
are zero. Full CycloneDX remains105 components/13 findings and four CVEs with
other-vendor HIGH ratings. Preserve every finding and the source/package
assessment mismatch. c-ares package identity is1.34.9-0mediguard1 in the SBOM;
absence of a scanner finding does not prove complete advisory coverage.

Separate bounded presence probes confirm the Perl core interpreter works while
Archive::Tar is unavailable through its normal module path and absent from
perl-base's package file list. The candidate still has nsenter2.41.3; upstream
[advisory](https://github.com/util-linux/util-linux/security/advisories/GHSA-55fx-f4gg-cfhj)
and [Ubuntu status](https://ubuntu.com/security/CVE-2026-78408) retain that issue.
No namespace/exploit action is run. These are component-assessment inputs,
not waivers. Independent review, complete embedded SBOM, maintained locked build
recipe, other compiler warnings and full release acceptance remain MG-107/064/065.

Actual ignored evidence is checkpoint80-cares-source-complete-proof.json,
checkpoint80-cares-typed-key-proof.json, checkpoint80-cares-typed-build-proof.json,
checkpoint80-cares-final-regression-proof.json, checkpoint80-final-packaged-probe-
proof.json, checkpoint80-runtime-qualification.json and
zeek-security-scan-fad68110536b475da8c81b0e08e6ced4/execution-summary.json.
The generated [review](../infra/zeek/cares-source-candidate-review.json) binds
their observed source/package/build/scan results. The full goal remains active;
all retained P1/P2, native/live and external authorization gates remain required.

Native git apply --check and actual zero-context application pass against a clean
verified source copy; its resulting bytes equal the compiled patch hash. Final
C/patch bytes are copied unchanged from their observed execution sources. This
checkpoint adds review artifacts and a reproducible native regression, while
the complete locked source build recipe remains a separate required deliverable.
Application Python/TypeScript behavior, schema/contracts/dependencies and active
CI/runtime/fixture pins remain unchanged from checkpoint79.

## Maintained native command and local checks

The copied maintained C source compiles and runs successfully under the same
fatal-warning settings, from a read-only host mount and private16MiB executable
tmpfs. Execution-bound C hash remains4bb5a5d3. This command uses the already
qualified local build image; it is not the outstanding complete source recipe:

```powershell
$regressionSource = (Resolve-Path tests/cares_regression.c).Path
docker run --rm --pull never --network none --read-only --cap-drop ALL `
  --security-opt no-new-privileges --user 65532:65532 --pids-limit 64 --memory 128m `
  --tmpfs /tmp:rw,nosuid,nodev,exec,size=16m `
  --mount "type=bind,source=$regressionSource,target=/probe.c,readonly" `
  --entrypoint /bin/sh sha256:bc58a8dedef7b59a56385d5632d14d3e12ea8e8c61d499dc71c92961d6673fce `
  -c 'cc -std=gnu11 -Wall -Wextra -Werror -O2 -I/opt/cares/include /probe.c -L/opt/cares/lib -Wl,-rpath,/opt/cares/lib -lcares -o /tmp/probe && /tmp/probe'
```

Existing profile regressions pass8 cases in0.27s. Native hashes, package/runtime
identity, exact source patch application, NDEBUG rejection and all scoped
qualification remain bound by their actual proofs. Complete backend/browser/
resource acceptance is the unchanged application result in checkpoint79;
this increment does not rerun or newly claim those full gates. No provider key
is used. Next MG-107/064/065 source/component/recipe and MG-099/full retained
feature work remain; the goal stays active.

Initial full source scan flags seven raw hexadecimal digests in the generated
review. Verify each against its actual database/report/source-patch input, then
regenerate with the existing sha256: typed-digest convention. All underlying
evidence is unchanged; no scanner filter or exclusion is added. Preserve the
initial findings instead of misreporting them as a clean first scan. Inventory
generation verifies573 paths,309 document links, eight unchanged active pins/
CI/fixtures/locks and three original Zeek patches. An additional check verifies
all five source-candidate patches and the native execution hash. The maintained
PowerShell example parses with zero errors, and all13 doctor/service checks pass.

Regenerated full source scan passes567 text files with zero findings. Final
changed-file scanning and staged byte checks retain the exact observed native
source/patch and all selected severity/full-SBOM evidence. No source credential,
runtime/provider activation, scanner exception, remote push or deployment is
introduced by this checkpoint.
