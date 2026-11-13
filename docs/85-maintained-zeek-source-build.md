# 85 - Maintained Zeek source inputs and build diagnosis

Issues: MG-107/064/065; [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md),
[compiler evidence](84-ubuntu-compiler-remediation.md). Source preparation is
verified; complete linked source-build acceptance remains in progress.

Move the verified compiler-text selections into a maintained source lock and
preparer. Include pinned Zeek/submodules, libpcap, c-ares, publisher SQLite and
the reviewed util-linux source/packaging selections. Keep the five excluded
sample/Docker aliases excluded and validate the three retained source aliases.
Only declared regular source members are read from publisher archives. Do not
extract upstream test corpora, capture data or arbitrary archive paths.

Use content-addressed verified cache entries, bounded software downloads without
credential/proxy inheritance, deterministic source archives and a fresh allowlisted
build context. Existing corrupt cache entries must fail rather than be silently
replaced. Bind maintained patches, native regressions and build recipes to the
lock. Reuse the pinned compiler and build all dependencies from these inputs;
previous Zeek/Broker/BinPAC binaries cannot satisfy the build.

Run meaningful preparer trust-boundary tests, the actual offline source build
and native regressions. Preserve configure/compiler failures and fix actual
causes without weakening checks. Full packaged-runtime metadata parity, compiled
embedded attribution/SBOM, all findings/advisory/independent release gates and
the complete [feature ledger](28-implementation-roadmap.md) remain required.
No active runtime/profile/CI/fixture pin or application data changes are planned.

## Source and preparation evidence

The generated source lock selects 5,617 files/53,532,738 bytes from 21 components,
with three declared source aliases. Git inputs bind full commits, SHA256 and Git
blob identity. SQLite 3.54.1 binds publisher ZIP SHA256/SHA3 and reads only its
two required regular source members. Both util-linux archives bind authenticated
Snapshot archive hashes. Their selected source modes are normalized to 0644/0755;
source bytes and original modes remain attributed. Five sample/Docker aliases
remain excluded. The lock is compiler-input attribution, not a compiled SBOM.

The preparer checks local input hashes before acquisition, ignores environment
credentials/proxies, rejects redirects, bounds downloads and archive traversal,
and never extracts publisher archives. Only declared regular members are read.
Corrupt cache entries fail without replacement. A fresh default-deny context
contains the deterministic archive and the exact checked build inputs. No .env,
private bundle, packet corpus or prior compiled binary is copied.

Actual preparation contexts hoy519aj, _qcij_tp, 4s41mb9m and ym53rykk produce the
same source archive 2e6c4e83. The current context binds lock dd827b8e and 20 local
inputs, including the CAF regression and both focused patches. Cached source
acquisition is verified locally; clean-machine publisher availability remains
separate acceptance work. Original logs and preparation JSON remain under
artifacts/zeek-source-context-* and artifacts/checkpoint85-*.

## Reproduced compiler failure and focused correction

The initial complete recipe passes libpcap/c-ares builds and native controls,
then fails CAF config_consumer.cpp under GCC 15, C++20, -O3 and -Werror with
maybe-uninitialized diagnostics. Retain terminal failure 64701 and its original
source-build proof/log. A diagnostic image reproduces the exact compile command
without completing or accepting the production build.

Constructing a complete config_value before vector insertion resolves the exact
minimized command in 2.52 seconds, with empty diagnostics and unchanged compiler
flags. The one-line patch replaces forwarded emplace_back with push_back of an
explicit config_value. This is a compiler-visible construction rewrite; no runtime
undefined behavior or upstream security fix is inferred. The native regression
checks all value alternatives, repeated nested maps/lists and integer overflow,
with an NDEBUG rejection control. Its syntax check passes against the exact CAF
source/generated headers. Execution in the complete linked build is still needed.

Build session 72592 passes the formerly failing config_consumer.cpp, then stops
at CAF network middleman.cpp: GCC 15 rejects a redundant move when passing a URI
to make_node_id. That complete build is terminal 1 and retained. An exact-command
probe reproduces this failure in 5.33 seconds; removing only the redundant move
passes in 4.92 seconds with empty diagnostics and unchanged flags. The regression
also checks URI-to-node conversion and preserved configuration data, without
opening a socket or performing resolution. Its final syntax check passes.

Build session 63859 uses context ym53rykk, compiler 142d6fec and network-none RUN
steps. Its log is artifacts/checkpoint85-source-caf-two-fixes-build.log. Ninja
keeps collecting independent compilation failures while retaining a failing exit
status. The job remains live at this entry; neither complete linking nor native/
runtime acceptance is claimed. Resume that handle and inspect authoritative
process state before restarting any build.

Ruff/format, strict mypy and all 45 source/compiler/profile cases pass. The
repository-lock regression catches local-input drift; the context test also
rejects changed local inputs before any acquisition. The doctor reports ready
with ten foundation/tool/config checks; it is not a new service or app acceptance
run. The source secret scan reports one Base64-entropy finding on a public JSON
path, zeek/auxil/prometheus-cpp/WORKSPACE. Its declared upstream Git/SHA256 identity
and cached 149-byte Bazel configuration verify. Retain this classified pathname
false positive without adding exclusions or claiming an empty scanner report.

## Reproduction

First reproduce the isolated compiler from [checkpoint84](84-ubuntu-compiler-remediation.md).
Use the locked project Python environment and run from the repository root:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_zeek_source.py -q
$taskPreparation = .venv\Scripts\python.exe -m scripts.prepare_zeek_source | ConvertFrom-Json
docker build --network none --platform linux/amd64 --tag mediguard-zeek-source:checkpoint85-locked $taskPreparation.context
```

Preparation requires public software downloads on a cache miss. Build RUN steps
are offline and assert the exact installed compiler package graph before source
compilation. Two compiler jobs bound resource contention. This is an isolated
source-build candidate, without a packaged runtime, live capture or deployment.
No new API, migration or feature contract is introduced.
