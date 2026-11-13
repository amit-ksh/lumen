# 86 - Linked dependency regression qualification

Issues: MG-107/064/065; [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md).
After source-preparation checkpoint b926378. This verifies the linked CAF
and Broker/SQLite regressions, not the complete Zeek source build or a release.

## Actual failures and diagnosis

Build 63859 is terminal 1 after all 351 CAF/Broker compilation/link steps and
Broker installation pass. The regression assumes installed CAF headers, but CAF
is an internal source/build dependency. The recipe now uses its actual source/
generated headers and built static archive, separating build/install from tests.

Build 62318 then compiles/links the regression but exits 139 when executing it.
The preserved completed Broker layer produces diagnostic image 300a6444 without
recompiling or accepting the failed full recipe. Its exact release-command
reproducer compiles successfully and crashes in 0.019s under non-root/read-only/
network-none execution. Core dumps are disabled. Primitive/nested/root cases
are progressively isolated; the crash reduces to standalone URI parsing.

An ASan/UBSan test-translation-unit probe locates a null type-metadata access in
CAF error/message cleanup during URI-host parsing. The pinned CAF_MAIN entry
point explicitly calls core::init_global_meta_objects before normal application
work. The standalone regression omitted that required initialization. Adding it
before the existing checks resolves the minimized case and complete regression.
This is a test-harness correction, not an inferred production vulnerability or
a change to the two earlier compiler fixes.

## Observed verification

The exact final repository test bytes pass both -O3/fatal-warning execution and
ASan/UBSan test-translation-unit execution against the same release CAF archive.
Both runs have exit 0 and empty stdout/stderr. CAF itself is not rebuilt with
sanitizer instrumentation here; no full-library sanitizer coverage is claimed.
NDEBUG compilation fails at the explicit assertions-enabled guard as required.
The unchanged cases cover all configuration value alternatives, repeated nested
maps/lists, overflow and URI-to-node conversion with preserved configuration.
No DNS resolution, socket, actor system or external API is used.

The same completed Broker image also verifies embedded SQLite 3.54.1, thread
safety and omitted extension loading. Exact native SQL/binding/rollback/error/
WAL isolation/busy/checkpoint/reopen/read-only checks pass under non-root/read-
only/network-none execution with private 16 MiB tmpfs. SQLite's NDEBUG control
is rejected. CAF archive, Broker binary and actual patched/compiler source
hashes are recorded. This does not verify Zeek's separate embedded SQLite copy.

Ruff/format, strict mypy and all 45 source/compiler/profile tests pass. All 13
doctor/tool/config/API/web checks pass without resetting data or services. Source
preparation again produces archive 2e6c4e83 with 5,617 inputs, 21 components and
20 checked local inputs. Current context ocxvqwjq binds lock 158c265b. The prior
source-candidate review remains historical at b926378; its old recipe/lock hashes
are not substituted for current evidence.

## Full-build continuation and remaining gates

Session 84509 is terminal 1. Its full recipe passes CAF/NDEBUG, SQLite and
util-linux/native steps, then Zeek configuration fails because the selected
source tree lacks repo-info.json. Preserve the failure proof/log; no Zeek binary
or full source-build image is produced. CMake compatibility is not inferred as
the cause. The required repository metadata is the next implementation task.

The exact completed dependency prefix builds image 014e5ce0. Fresh non-root/read-
only/network-none execution passes all five native regressions and four NDEBUG
controls with private 16 MiB scratch. CAF/Broker binary identities match the
earlier diagnostic image; patched util-linux source hashes match checkpoint82.
No Zeek binary is present. This is an isolated dependency build, not a runtime.
Controller/log/proofs remain artifacts/checkpoint86-*; all handles are terminal.
Generate repository metadata from the pinned source records, re-run actual Zeek
configuration/build, and preserve all subsequent diagnostics.

Reproduce the pinned compiler from [checkpoint84](84-ubuntu-compiler-remediation.md),
then run from the repository root with the locked environment:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_zeek_source.py tests/test_zeek_builder.py tests/test_zeek_profile.py -q
$taskPreparation = .venv\Scripts\python.exe -m scripts.prepare_zeek_source | ConvertFrom-Json
docker build --network none --platform linux/amd64 --tag mediguard-zeek-source:checkpoint86-locked $taskPreparation.context
```

The current isolated source build, staged binary hashes/version, fresh installed
provenance, runtime packaging/strict metadata parity, complete compiled-component
SBOM, all retained advisories and independent release review remain required.
All retained P1/P2/provider/capture/remote/fresh-machine requirements remain open.
No active runtime/profile/CI/fixtures/app dependency locks, API/schema or private configuration,
developer data or user stash are changed. No promotion, push or deployment.
