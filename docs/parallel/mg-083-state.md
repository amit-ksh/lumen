# MG-083 independent adapter checkpoint

Status: remaining local MG-083 E2E work is complete and committed on
17 November 2026, including the user-approved dev integration files, normal
locked setup and portable source-distribution tests. No local implementation or
test-setup work remains. Primary integration, remote CI, destination authorization
and release acceptance remain separate. No primary checkout work, service,
destination or provider enablement is authorized by this goal.

## Goal continuation: normal CI setup and portable package E2E

The user explicitly approved extending this isolated branch to `pyproject.toml`
and generated `uv.lock` so the remaining test dependency setup can be finished.
No primary checkout file is edited. All other scope restrictions remain.

A new clean environment created by the ordinary locked workspace sync reproduced
the actual missing-`jsonschema` collection error (`base-gate-red.xml`,0.82s).
The first offline dependency-resolution attempt failed due to missing registry
metadata; an approved public metadata fetch resolved it. `uv add --dev --no-sync
jsonschema==4.26.0` updates one dev declaration and generates74 added lock lines.
All81 previous package name/version/source identities remain unchanged. The five
new exact identities match the previously audited adapter test lock: attrs26.1.0,
jsonschema4.26.0, jsonschema-specifications2025.9.1, referencing0.37.0 and
rpds-py2026.9.1 (`dev-lock-identity.json`). All five are absent from the production
export. No API/runtime dependency is added.

The same fresh environment then passes114 adapter tests through ordinary
`uv sync --locked --all-packages` / `uv run --locked --all-packages pytest`,
with no extra pip-install step. The existing CI workflow already performs that
setup, so no workflow edit is needed and the earlier manual-install handoff
requirement is resolved. This is actual local locked execution, not remote CI.

The new persistent `test_installed_pipeline_in_isolated_process` invokes Python
`-I` in a temporary directory, with only SystemRoot on Windows and no copied
host/provider environment. A reviewed packaged fixture goes through actual
catalog validation/parsing, source-context normalization and both adapters;
the parent validates standards/schema fields, installed-module identity and
untyped/oversized/forged-authority rejection. It runs in both editable and wheel
installations. No new product CLI, endpoint or operational wrapper is introduced.

An extracted source-distribution run then exposes two genuine missing checkout-
fixture failures in0.80s (`sdist-fixture-red.xml`,112 deselected). The shared test
factory now reuses existing `reviewed_input` and its real packaged normal fixture
ID/key, removing the root-file dependency. All114 tests pass from the corrected
source archive using installed wheels, Python `-I` and an archive-only confcutdir
in4.46s (`sdist-e2e-green.xml`). The API wheel is byte-identical to the corrected
runtime wheel already accepted below; only tests and dev setup change here.

Final current gates:

| Gate | Actual result |
|---|---|
| Missing dev dependency red | Fresh ordinary locked environment cannot collect `jsonschema`;0.82s, `base-gate-red.xml` |
| Ordinary locked setup after approved fix | **114 pass4.87s** without separate pip step; `base-gate-green.xml` |
| Final packaged-fixture test source under normal locked setup | **114 pass4.52s**; `base-gate-final.xml` |
| Installed-wheel suite with isolated child-process E2E | **114 pass5.11s**, no skipped tests; `e2e` run in the wheel environment |
| Checkout-only fixture red from actual source archive | **2 fail0.80s**,112 deselected; `sdist-fixture-red.xml` |
| All tests from corrected extracted source archive and installed wheels | **114 pass4.46s**, no skips/errors/warnings; `sdist-e2e-green.xml` |
| Complete final API/contract unit gate, exact final Python/config source | **543 pass93.31s**, no skips/errors/warnings; `e2e-full-final.xml`. Earlier543/56.53s is preserved as earlier-source evidence |
| Whole-repository Ruff and formatting | Pass; **261 files** already formatted |
| API/contract/runtime strict typing | Pass, **119 source files** |
| Final API distribution | Wheel/source archive builds; runtime wheel remains exactly `a0a30514d24dac9aac7311fd815e975923adc558681afb8f0a4b6d6dec5a271b`, byte-identical to the previously tested corrected runtime |
| Production dependency export | All five schema-test packages absent; no production dependency change |
| Updated hashed workspace dev audit | **79 packages, zero skipped, zero known advisories**; `e2e-dependency-audit.json` |

The audit command emits redundant-`--no-deps` guidance despite the actual complete
hash-locked requirement file; it exits0 with no advisories. No scan threshold or
dependency identity is changed to suppress results. `e2e-acceptance.json` records
actual code/config hashes and the audit coverage. No full shared PostgreSQL,
browser, capacity or remote CI result is inferred from these scoped local gates.

## Earlier corrected local acceptance

Corrected local adapter acceptance was committed on 17 November 2026.
User-requested continuation found and corrected a target-field semantic gap.
All542 local units,113 installed-wheel adapter tests and119-source typing pass.
All4 changed text files pass the unchanged secret detectors; tested Python
source hashes match. Integration, delivery and release acceptance remain open.

## Continuation: ICMP and unknown-transport semantics

Primary is independently finishing MG-070; no primary source/service was changed.
This is an MG-083 correction, not new collection, routing or delivery scope.
Original acceptance below remains historical evidence for its exact source; it
does not establish correct ICMP port/IANA semantics.

Official Zeek9.0.1 connection documentation describes ICMP pseudo-ports. Its
transport enum has only the broad `icmp` label, with an ICMPv6 flag elsewhere.
The pinned ECS network definition distinguishes exact IANA names, including
`ipv6-icmp`; canonical metadata does not retain numeric IP protocol or ICMPv6
flag. Initial mappings wrongly emitted those pseudo-ports as target endpoint
ports and broad `icmp` as the exact IPv6 IANA name. Unknown transport also cannot
establish the meaning of its numeric endpoint fields.

All8 focused regressions reproduce before implementation in2.49s
(`protocol-semantics-red.xml`):4 ICMP pseudo-port cases across IPv4/IPv6 and both
targets,2 IPv6 exact-name cases,2 unknown-transport port cases. Each ICMP case
uses synthetic metadata through real parsing, normalization and conversion;
original retained facts pass before target assertions fail. This isolates the
adapter boundary, so no shared service or speculative instrumentation is needed.

One small shared endpoint helper now emits standard ports only for TCP/UDP.
Both standard protocol-name mappings also require TCP/UDP. All original ICMP/
unknown numeric values and transport labels remain in the exact metadata section.
No replacement IANA name, ICMP type/code or port interpretation is invented.
Earlier zero/null tests now assert this documented meaning, with zero still
retained and emitted for TCP/UDP. Official schemas and version pins do not change.

Actual correction gates:

| Gate | Result |
|---|---|
| Focused red, `pytest ... -k 'zeek_icmp or unknown_transport_does' -W error` | All8 fail in2.49s before implementation;105 deselected; `protocol-semantics-red.xml` |
| All adapter schema/precision tests, editable installed code | **113 pass in3.91s**, `-W error`; `protocol-semantics-green.xml` |
| Full local API/contract unit regression | **542 pass in53.32s**, no skips/errors/warnings; `protocol-regression-final.xml` |
| Repository Ruff / format | Pass; **261 files** already formatted |
| Strict typing with actual workspace sources | Pass, **119 source files** |
| Corrected API wheel and source distribution | Build in `artifacts/mg083/protocol-dist`; source archive contains byte-identical corrected module |
| Offline corrected wheel install | Same independent wheel environment, only API distribution replaced with the exact new wheel using `--offline --force-reinstall --no-deps`; no dependency mutation |
| Wheel identity | Both adapter and contracts import from wheel `site-packages`; both source hashes match this isolated checkout. `protocol-wheel-identity.json` |
| All adapter tests against corrected installed wheel | **113 pass in3.63s**, `-W error`, no skips/errors/warnings; `protocol-wheel-final.xml` |

Corrected API wheel SHA256:
`a0a30514d24dac9aac7311fd815e975923adc558681afb8f0a4b6d6dec5a271b`.
Corrected adapter source SHA256:
`8300af6d445235768d88b808e021268a6971636ee71cda3a53280488c6054230`.
These supersede the earlier wheel/source identities for current local acceptance;
the original receipts below are preserved. `protocol-source.json` records the
four-file correction scope: module, test, mapping and this state. No other file
changed. Dependencies are unchanged; the earlier79-package audit remains
evidence for the same package identities, not a newly rerun audit.

## Checkpoint commits

- `ee48050950a103d532ddcbd1147a0a3b31e737ac`: complete local implementation,
  tests, pinned upstream schema/license identities, decision and actual evidence.
  All12 staged paths were scope-checked; the final10-text-file secret scan had
  zero findings and staged whitespace passed. Worktree was clean after commit.
- `13a350e`: original documentation-only checkpoint records the initial exact
  implementation identity and durable handoff.
- `a9e68dfdc1a3d2f5a1c40ecf040cd4e5986a54ea`: corrected ICMP/unknown field semantics,
  8 reproduced regressions,113 installed-wheel tests and542 local units, mapping
  updates and exact new wheel/source identities. Worktree was clean after commit.
- The following documentation-only checkpoint records that exact correction
  identity. Integrate the complete `codex/mg083-ocsf-ecs` history, including the
  semantic correction, rather than only the first implementation commit. No push
  or integration was requested or performed; no agent co-author was added.
- `06cc3cb728517f0aa039702709f3f2339661836d`: completes the explicit remaining-E2E
  goal with portable fixture tests, the isolated-process E2E check, approved dev
  manifest/generated lock integration, final543 local tests and114 source-package
  tests. All5 staged text files passed source scope/secret/whitespace checks;
  the worktree was clean after commit. The following documentation-only commit
  records this exact identity and completion for durable continuation.

## Isolation and continuation

- Baseline: `c84f830195f9e32c3459f9c5cfebc8d195288ee0`.
- Branch: `codex/mg083-ocsf-ecs`.
- Owned checkout: `C:/Users/<user>/.codex/visualizations/2026/11/16/01a1e598-827b-72e3-9cf5-0c9c0d1bc2ac/mg083-worktree`.
- Common repository: `D:/personal/apps/mediguard/.git`; initially clean.
- Prepared `mediguard-ocsf-ecs` worktree could not attach: app reported another
  task owns it. Replacement app create request returned no result and no attached
  artifact; no registered replacement existed in Git. An approved explicit Git
  worktree creation succeeded at the path above, followed by successful app
  `attach_worktree`. Both original checkouts remain untouched.
- Use this checkout explicitly in every command. Do not use primary services,
  databases, private files, environments or provider credentials.
- Local Python: `.tools/python/cpython-3.13.18-windows-x86_64-none/python.exe`.
  Locked environment: `artifacts/mg083/venv/Scripts/python.exe`. The initial
  `.venv` points to protected global Python and is not acceptance evidence.
  Sandbox reads of installed wheel files fail; run necessary environment checks
  with approved escalation. Do not misreport these failures as passes.
- No services started/stopped, no database accessed, no external AI enabled.
- Primary chat owns daily 05:00 Asia/Calcutta scheduling. Do not duplicate it.

## Scope and plan

MG-083 is the retained versioned OCSF/ECS adapter from
[backlog](../22-issue-backlog.md) and [roadmap](../28-implementation-roadmap.md).
Read AGENTS.md, implementation/feature-plan/ingestion skills, repository audit,
scope, requirements, architecture, data contracts, sensor specification,
implementation state and ADR-0004/0009/0010/0021/0027/0037.

1. Pin official OCSF 1.6.0 and ECS 9.2.0 definitions and source identities;
   document a closed metadata mapping and exactness/omission policy.
2. Write failing deterministic tests against the approved typed metadata DTOs,
   then implement only local conversion with trusted context checks and bounds.
3. Verify mapping/schema failures, precision/null/provenance/Unicode/IPv4/IPv6,
   installed-package identities, wheel inclusion, static checks and scans.
4. Record actual evidence and local checkpoint commits. Leave shared roadmap,
   backlog, implementation-state and generated CONTENTS updates to integration.

Expected reach: new adapter module(s), adapter tests/schema pins and this
adapter-specific documentation. No API routes, ingestion/detection/auth changes,
database migration, browser/generated contract change or delivery. MG-084 owns
authorized destination delivery. Original release/authorization gates remain.

## Evidence so far

- App attachment and Git common-directory/branch/status checks pass.
- Pinned `uv 0.13.7 sync --locked --all-packages --group dev` succeeds in the
  independent environment (78 installed packages, Python 3.13.18).
- Downloaded official ECS `v9.2.0/generated/ecs/ecs_flat.yml` (926116 bytes).
- OCSF endpoint discovery first returned 404s and an HTML page; those are not
  schema evidence. Actual JSON Schema downloaded from
  `https://schema.ocsf.io/schema/1.6.0/classes/network_activity?profiles=`.
- Public documentation consulted: OCSF versioned Network Activity 4001 and
  official OCSF server router; ECS tagged release and generated schema docs.
- Initial environment imports failed because protected global interpreter and
  installed-file sandbox access. Approved identity/schema inspection is next.

## Implemented scope and exact pins

See [decision MG-083-D1 and complete mapping](mg-083-adapter.md). Source pins:

| Target | Upstream tag / commit | Original artifact SHA256 |
|---|---|---|
| OCSF 1.6.0, Network Activity 4001, no profiles | `1.6.0` / `d0cd8a0fef198bf93086044e33fda6d80c74b9ef` | `0a7f5cabc5fb25f783fe313f43d25ab1cf6d811e01faae5b3d3c2e51b2d81174` |
| ECS 9.2.0, selected network fields | `v9.2.0` / `6d26a0bd05cef01a4e820d0c630ea388a40c013d` | `347a98454b99ce0906176005d8a0a3c59c0b2bb7ee3966c2e4c8040247e608fa` |

The public OCSF version API independently returns 1.6.0. Initial tag lookup with
`v1.6.0` failed; corrected to actual `1.6.0`, including license and documentation
links. The OCSF official full generated JSON Schema and complete ECS field YAML
are vendored unmodified as lossless gzip with licenses and `sources.yml`.
No hand-written schema subset is represented as full standards conformance.

Two local conversion functions revalidate the closed typed canonical event and
trusted source context, reject mismatched authority/provenance, and emit at most
16 KiB deterministic JSON. Both retain all33 explicitly named canonical fields,
exact clocks/decimal duration/counter strings and nulls in a named custom section.
Network records have unknown alert severity and evidence confidence; original
identity confidence remains independent. No totals, service/protocol from ports,
failure/compromise/control/clinical facts, raw body, credentials or new telemetry
are generated. No IO, public route, migration or provider/egress activation.

Files added, all within the agreed adapter scope:

- `apps/api/src/mediguard_api/adapters/{__init__,network}.py`.
- `apps/api/tests/adapters/test_metadata_adapter.py`.
- Adapter-only test `requirements.in` and generated hashed `requirements.txt`.
- `apps/api/tests/adapters/schemas/`: two compressed original schemas,
  `sources.yml`, `OCSF-LICENSE`, `ECS-LICENSE`.
- This continuation state and `docs/parallel/mg-083-adapter.md`.

At the original implementation checkpoint, no existing production file, shared
manifest/lockfile, browser/generated contract, global state/roadmap/backlog/
CONTENTS, CHANGELOG or migration was modified. The later user-approved dev-only
manifest/lock extension is recorded above; production dependencies stay unchanged.

## Actual verification and failures

All commands below ran explicitly in the isolated checkout. Installed imports
were checked against this checkout before tests. Base setup uses pinned uv0.13.7,
Python3.13.18, `uv sync --locked --all-packages --group dev`, and the separately
hashed five-package schema-test lock. The latter adds no runtime dependency.

| Gate / actual command | Result |
|---|---|
| Pre-implementation `pytest .../test_network.py` | First test import used a nonexistent fixture helper; fixed. Corrected red proves `mediguard_api.adapters` absent, collection error in0.64s; `red-missing-adapter.xml` |
| First adapter run | 79 pass/3 fail in4.07s; two wrong trailing-zero expectations and one scientific-vs-fixed decimal representation. Also exposed serializer warnings containing deliberately invalid test values. Fixed exact decimal rendering, the expectation and warning suppression at the boundary |
| Intermediate strict adapter run | 89 pass in3.47s, `-W error`, no warnings |
| Expanded `pytest apps/api/tests packages/contracts/tests -q -W error` | Initial collection filename collision with existing `test_network.py`; renamed adapter test. Final **534 passed in57.98s**, no skips/errors/warnings; `local-regression-renamed.xml` |
| `ruff check apps packages scripts tests` | Pass |
| `ruff format --check apps packages scripts tests` | **261 files** already formatted |
| `mypy apps/api/src packages/contracts/src packages/runtime/src` | Pass, **119 source files**. An earlier adapter-only invocation could not locate typed workspace imports; including the actual workspace sources resolves that check |
| `uv build --all-packages` | All four wheels and source distributions build |
| Fresh wheel installation | First offline dependency attempt fails due to incomplete public cache. Hash-verified locked dependency installation succeeds; all four project wheels then install offline with `--no-deps` |
| Wheel module/distribution identity | Adapter and contracts imports are under the fresh wheel environment's `Lib/site-packages`; API installed distribution and wheel include both adapter modules; sdist includes adapter and official schema fixtures |
| `wheel-venv/.../python -m pytest apps/api/tests/adapters -q -W error` | **105 passed in4.88s**; after final manifest adjustment, **105 passed in3.43s**, no skips/errors/warnings; `wheel-tests-final.xml` |
| Final API rebuild | Wheel SHA256 remains exactly `48056402678d893ab4ae2b823e08e16c5997f67b237f05fb43e677c309289d43`, identical to the wheel tested above. Final source archive contains byte-identical current `sources.yml` |
| `pip_audit --disable-pip --no-deps -r <locked export> -r <adapter hashed requirements>` | **79 dependencies, zero known advisories**; `dependency-audit.json`. Only public package identities are queried |
| Standard source secret scan | Completed original684-file scan reports exactly four public schema/commit hashes, no other findings. Changed only the adapter manifest to YAML with four exact standard public-identity annotations; single-file scan has zero findings in0.73s |
| Final adapter text scan | Same default plugins, no verification network calls, same three existing project filters, using standard `SecretsCollection.scan_file` serially: **10 text files, zero findings in1.55s**; `adapter-source-scan.json`. The two binary schema files are verified against original public SHA256 values |

The default broad secret runner was slow and a second45s invocation timed out.
A mistaken `--num-cores` attempt was rejected by the CLI; actual global option is
`-c/--cores`. A one-worker broad retry also timed out, not accepted as a pass.
Only revalidated owned scanner processes were stopped, with one exit race already
absent. No detector/filter was weakened; no primary service was touched. Scoped
serial scanning is the final changed-source gate, not a fabricated fresh clean
684-file scan. Keep these failures when integrating.

Tests cover both mappings, full official OCSF document validation, every emitted
ECS standard leaf type/enum, class/type arithmetic, all **12 reviewed packaged
fixtures / 1044 records per target**, exact UTF-8 JSON serialization, IPv4/IPv6,
zero ports/counters, null/unknown observations, all counter boundaries through
int64 maximum and2**53+1, UTC offsets/epoch/year1/year9999, fractional durations
under a tiny Decimal context, exact canonical round-trip, context mismatches,
untyped/malformed/oversized/Unicode/markup/unknown fields, invalid model-copy data,
atomic output bound, unsupported live/service data and no warning/value echo.

Durable local receipts are under `artifacts/mg083/`: JUnit files, `acceptance.json`
with actual source hashes, `upstream-identities.json`, `wheel-identity.json`,
`dependency-audit.json`, scans and built distributions. These are ignored local
evidence, not uploaded artifacts or proof of remote CI execution.

## Integration handoff and external gates

The primary chat must integrate these scoped commits deliberately; no push,
merge or cherry-pick was performed here. Do not copy environment/private files.

1. Integrate the complete branch, including the user-approved dev manifest and
   generated lock update. Standard `uv sync --locked --all-packages` now installs
   the schema-test requirement automatically. No separate CI dependency wiring
   remains; do not drop the lock/config delta when integrating adapter commits.
2. Update shared implementation-state, roadmap/backlog MG-083 local acceptance,
   traceability for the requirements above and generated inventory through its
   existing generator. Publish MG-083-D1 under the next available shared ADR ID
   if the primary integration requires numbered ADRs. No such global file was
   edited in this independently scoped checkout.
3. Preserve supported-field and standards-validation limits. Do not describe
   this local adapter as full OCSF/ECS certification, destination acceptance,
   authorized disclosure, SIEM delivery or completed release acceptance.

No DB integration/browser/capacity/production web build was run for this pure
local module. Existing API/contract unit and schema/package gates are the scoped
evidence. New public consumers, durable exports, auth/audit/tenant queries and
outgoing traffic belong to **MG-084**, with actual destination authorization and
its integration gates. No shared DB, Docker or ports5432/55432/8000/3001/3100 were
used. No provider credential/global key/private file was read or copied. External
AI remains disabled.

Parent-owned **MG-110**, then **MG-070**, remain independent. Existing **MG-107**
Zeek and **MG-109** database-image release blockers, **MG-099** shared capacity
variation, native/live/privacy, recovery and independent release gates remain.
No full sprint/tier/application closes. MG-083 makes no further scope changes
after this local adapter checkpoint. Daily continuation scheduling stays with the
primary chat.
