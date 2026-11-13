# 89 - Complete source recipe and staged qualification

Issues: MG-107/064/065; [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md).
After 75abac3. The complete maintained source recipe and scoped staged checks
pass. Minimal runtime, strict replay, compiled embedded SBOM and release
acceptance remain open. Whole-app acceptance remains checkpoint79.

## Correction and complete recipe

Checkpoint88 completed all 1,178 compile/link steps and DESTDIR installation,
then failed its last command because staging libbinpac.so was absent from the
loader search path. Dockerfile.source adds /staging/usr/local/zeek/lib to
LD_LIBRARY_PATH. Its final SQLite probe explicitly sets all staged script roots,
including builtin-plugins, uses fake DNS and private 16 MiB /tmp, and executes
the existing synthetic SQL regression. No packet input or capture is involved.

Exact maintained commands first pass against the prior completed diagnostic
prefix. Current full-build session 70280 then terminates 0, completing all 1,178
compile/link steps, installation, version and core SQLite probes. Image:
sha256:c885fdcbca5867b8a0a44d3c29755c0e6dc4cedc09b89e48c6e6fbbc3de0d697,
tag mediguard-zeek-source:checkpoint89-locked. It reports Zeek 9.0.1 and embedded
SQLite 3.54.1 with checked source ID, thread safety and omitted extensions. The
SQLite test's expected termination-signal stderr is retained. No warning policy
is weakened, and all ten source patches remain checked and applied.

Preparation k1bzmy_v binds lock 48623ffb and metadata f64c0378. Archive 2e6c4e83
remains unchanged with 5,617 upstream compiler-text entries and 22 local inputs.
The pinned compiler is 142d6fec; all build RUNs use network none and two jobs.
Source acquisition truthfully remains a partial compiler-text selection.
Use the existing preparation/build commands in
[checkpoint85](85-maintained-zeek-source-build.md); this increment adds no tool,
package dependency, application migration or new startup wrapper.

## Fresh execution and installed provenance

Nine fresh non-root/read-only/network-none checks pass: version, libpcap,
c-ares, CAF, Broker SQLite, trapped nsenter descriptor operations, BinPAC release,
BinPAC ASan with leak detection, and the Zeek core SQLite probe. Each uses
16 MiB private scratch, bounded memory/processes and no capabilities. No actual
namespace, credential, command-control, DNS request or capture path is exercised.
These are component checks, not whole-program sanitizer or product acceptance.

The first identity probe assumes a separate Broker SQLite C file and fails.
The actual maintained Broker wrapper compiles the same verified core amalgamation
into its own static target. Both real compile databases verify THREADSAFE=1 and
OMIT_LOAD_EXTENSION; the Broker header copy matches the core header. The failed
probe and all nine successful native results remain separate from the corrected
provenance proof rather than being overwritten.

CMake changes ELF library search paths during installation, so raw build and
staged binary hashes legitimately differ. The actual generated RPATH_CHANGE
operations are replayed on disposable copies. Their complete resulting bytes
match the staged Zeek and BinPAC executables exactly. This provenance operation
uses separate bounded 256 MiB scratch; all 21 inspected source, library, binary,
metadata, compilation and installation-rule files have actual SHA256 identities.
An earlier lookup of the wrong install-rule directory is retained as a failed
diagnostic. Staged Zeek SHA256 begins 423070c7. No copied binary or source is
modified in the image.

The compiled RUNPATH targets /usr/local/zeek/lib plus the Broker/libpcap/c-ares
/opt install roots. Runtime packaging must preserve these paths or qualify an
explicit relocation. The source image includes compiler/build/source files and
is not a minimal runtime. The generated
[source review](../infra/zeek/staging-source-candidate-review.json) binds 25 current
inputs and 15 actual proof/log files, verifies 25 historical inputs at 75abac3,
and retains every prior advisory and external/feature gate.

## Local recovery and quality

The existing Docker Desktop engine was stopped and has been started without
reset, upgrade or replacement. Developer PostgreSQL is healthy. Existing
mg.py api/worker-follow/web tasks restore API, continuous worker and configured
web 3001 with named runtime environment inheritance and AI disabled. All 13 actual
doctor --services checks pass after first-page compilation. Initial failed
readiness probes are retained. No migration/reset/seed, private configuration
change or action on another application's port 3000/container is performed.

All 51 source/compiler/profile tests, Ruff lint/format, strict mypy and generated
builder drift checks pass. Current full-build controller/log/proof are
artifacts/checkpoint89-build-source-staging.py,
artifacts/checkpoint89-source-staging-build.log and its matching-proof.json.
Fresh native, corrected provenance, quality and readiness files are the
checkpoint89 artifacts bound by the source review. All cited job handles are
terminal. Source build and scoped checks do not refresh whole-app acceptance.

## Remaining acceptance

Next MG-107/064/065: maintained locked runtime packaging of the qualified prefix
and actual library closure, strict header parity, complete compiled embedded
SBOM and every advisory/release gate. All prior findings remain unwaived.
MG-099 and every retained P1/P2/provider/capture/remote/fresh-machine/independent
commitment remain. No active runtime/profile/fixture/CI/app-lock promotion,
push/deploy, scope reduction or goal-completion claim.
