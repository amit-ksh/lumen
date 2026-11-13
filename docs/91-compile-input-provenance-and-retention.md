# 91 - Runtime compile-input provenance and local image retention

Issues: MG-107/064/065; [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md).
After bed5cab. This completes repeatable collection of observed runtime compile/
link inputs and local exact-image retention. It does not complete the embedded
component SBOM, advisory review, managed retention or release. All retained
feature commitments and whole-app checkpoint79 acceptance remain unchanged.

## Observed build inputs

[scripts/collect_zeek_compile_inputs.py](../scripts/collect_zeek_compile_inputs.py)
runs inside the qualified source image. It uses Ninja's expanded command metadata,
walks the final runtime link inputs, stops at compilation to exclude generators,
and requires valid compiler dependency logs. The generic Ninja input list omits
relevant compiler-discovered headers; the actual main.cc log has 498 dependencies.
Copied Broker Prometheus archives are matched by exact hashes to their nested
build producers. libkqueue has a nested Ninja build without a CMake compilation
database; actual Ninja/dependency records supply that evidence.

The Make portion reads the expanded nsenter/unshare prerequisites and confirms
both targets are up to date. Six direct objects and 34 libcommon archive members
are observed. Every archive member is byte-matched to a real object before its
compiler dependency record is accepted. This excludes unused stub dependency
records, including an unrelated common-library record not in the actual archive.
It neither rebuilds nor executes the namespace helpers.

Final collection covers 1,379 compilation units and 4,337 unique inputs, with 19
observed locked-source identities and no unmapped source-tree paths. This is an
input inventory, not a statement that every archive member/header emits retained
or reachable runtime code. Static archive membership is conservative.

| Input kind | Files | Remaining attribution |
|---|---:|---|
| Locked source | 2,364 | Finer attribution for vendored files inside parent projects |
| Generated input | 1,042 | Generator/template and component/version relationships |
| Installed project header | 86 | Installed-header ownership/version relationships |
| System header | 845 | Build package/source identities and advisory scope |

Known SQLite source inputs are required in both Zeek and Broker; RapidJSON's
actual header is required, and the BinPAC generator constructor is excluded from
runtime link units. Both copied Prometheus archives have exact producer matches.
The collector remains tied to the qualified source layout and target versions;
a reviewed source upgrade must requalify its specifications. It has no arbitrary
input-path/interface or capture API. All observed files are hashed after path/
size checks. Missing producers, stale/missing dependencies and unsafe inputs fail
closed. Assertions-disabled Python is rejected before image access.

The maintained command passes on source image c885fdcb under non-root/read-only/
network-none execution with 1 GiB memory and 64 processes. Its data equals the proven
prototype apart from the added source-lock binding and deterministic serialization.
Initial target-path, bundled-archive and Make discovery failures remain preserved.
Actual data/proof are artifacts/checkpoint91-maintained-compile-inputs.json and
artifacts/checkpoint91-maintained-compile-proof.json. The latter records the exact
Docker invocation; the script prints JSON to stdout inside the qualified image.
This is build provenance, not medical-device telemetry.

## Local image retention and loader controls

The exact compiler 142d6fec, source c885fdcb and runtime 2754ac76 are retained in one
334,268,928-byte archive after disk/headroom and identity checks. Its SHA256 is
sha256:34de277199782e58bfd6126cfbe9b05af1f12dcd1a1c24b3acb735783c6d4302.
Location: artifacts/zeek-retained-1c0ed2e0ba84436d93c0d659b8b5c618/qualified-images.tar.
The standard Docker archive has 57 members and only the three expected owned tags.

Docker rejects a 4 KiB truncated copy with short-read/EOF exit 1. Loading the intact
archive exits 0, and all original tag/image identities and archive bytes remain.
No existing image is deleted, no competing daemon is installed and no image is
published. This is a same-engine round trip. Fresh-machine import/rebuild,
retained source/package inputs and managed/off-host recovery remain required.
The local archive is ignored by Git; its identity is bound in the public review.

## Hash representation, tests and current limits

The historical runtime review remains byte-identical to bed5cab. Twenty input
hashes match raw Git blobs; the fixture manifest's recorded hash matches its
observed CRLF checkout representation exactly. Its LF-normalized bytes equal
Git. Neither fixture nor historical review is rewritten. The new review records
both observed-byte hashes and explicit canonical-LF hashes for portable Git
comparison, rather than pretending the old hash was a raw Git-blob identity.

All 67 related Python cases pass, including two new optimizer/missing-image
failure cases. Ruff/format and strict mypy pass. All 13 actual tool/config/API/
schema/web readiness checks pass without reset, migration or reseed. No runtime
or application code is changed; active runtime/profile/CI/fixtures/app locks,
private files, databases and user stash are preserved.

The [generated review](../infra/zeek/compile-input-candidate-review.json) binds 14
current inputs/17 proof files and verifies 21 historical inputs with their exact
representations. All export/load/collection/test jobs are terminal. No full
browser/performance/application acceptance refresh is inferred from these checks.

The existing same-chat continuation task is active every four hours, starting
13 November 2026 at 23:56:23 IST. It resumes authorized development from current
state when the app and usage availability permit, respects later explicit pause/
cancellation, and stops after verified completion. It cannot reset usage limits
or detect their exact reset time. Keep the computer on and Codex running for
local scheduled work; this is an app task, not a new project daemon.

Next MG-107/064/065: attribute generated/installed/system and vendored inputs to
explicit versioned components, produce/assess the complete compiled embedded
SBOM, then finish retained-input, fresh-machine and independent release gates.
The 12 runtime scanner findings/two higher-rated IDs and prior compiler/source
advisories stay unwaived. MG-099 and every retained P1/P2/provider/capture/remote/
fresh-machine commitment remain. No active promotion, push/deploy, scope reduction
or goal-completion claim.
