# 87 - Source repository metadata and configure qualification

Issues: MG-107/064/065; [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md).
After 9395e5e. This qualifies source metadata and actual Zeek configuration;
complete compilation/runtime/compiled SBOM/release acceptance remains open.

## Reproduced failure and implementation

The exact pinned collect-repo-info.py command fails with exit1 and the missing
repo-info.json diagnostic in dependency image 014e5ce0. The upstream helper's
archive fallback requires that file when no Git checkout exists. No fake .git,
branch, tag, describe or clean-working-tree claim is created to bypass it.

The maintained source preparer derives the version from verified zeek/VERSION
and binds the pinned core/submodule commits, selected component roots and nine
patch hashes. It rejects wrong core identity/version, tampered version bytes,
misattributed files, unsafe or duplicate Git component roots. It records verified
text-subset acquisition, git_checkout=false and source_tree_complete=false.
The exact source-lock hash binds the compiler/local input graph. Canonical JSON
is copied separately into the source tree before configuration. It is source
attribution, not proof of every compiled embedded component or a release SBOM.

The existing disabled-Spicy metadata patch remains unchanged. Actual upstream
collection preserves all 15 selected submodule identities and reports only the
included zeek-packet-source-udp plugin; zkg metadata does not advertise Spicy.
The header-only product profile and its authorization boundaries are unchanged.

## Actual evidence

All 51 source/compiler/profile cases, Ruff/format, strict mypy and all 13 local
doctor/tool/config/API/web checks pass. Context tests verify the generated JSON,
source-lock/hash binding and absence of .git/private files. Failure cases reject
unproven source identity/version and ambiguous module roots without weakening
existing source download/cache/archive controls.

Actual contexts 36w296fb and k9tjo1cb have identical source archive 2e6c4e83 and
repository metadata 78609e22, under source lock 33440cb5/20 local build inputs.
The source selection remains 5,617 compiler-text entries; generated metadata is
a separate context file. Actual upstream collection succeeds in a non-root/
read-only/network-none container using the checked metadata. The full Zeek
configure command then exits0 in an isolated network-none build container.

CMake emits retained deprecation/non-Git/unused-option diagnostics. Successful
configuration does not mean an empty diagnostic stream. No warning suppression,
policy downgrade, test weakening or compile-success inference is added. The full
recipe retains fatal compile warnings and collects independent Ninja failures.

## Full build and continuation

Build session 62683 is terminal1. The exact full recipe passes dependency/native
steps and Zeek configuration, then fails BinPAC pac_cstr.cc under unchanged
-O3/-DNDEBUG/-Werror with a stringop-overflow diagnostic. The warning identifies
new_s[i - 1] when i may be zero in the string-literal constructor. Independent
Ninja work continues as configured; libbinpac.so links, but the BinPAC executable
and dependent Zeek compilation do not finish. No full source image or staged
Zeek binary is produced. Preserve the actual failure, without inferring a new
vulnerability or suppressing the warning.

Context: artifacts/zeek-source-context-k9tjo1cb.
Controller: artifacts/checkpoint87-build-source-repository.py.
Log/proof: artifacts/checkpoint87-source-repository-build.log and the matching
-proof.json file. All cited handles are terminal. Next reproduce/minimize the
exact BinPAC command and validate string-literal bounds/escape behavior before
changing its source, then re-run the full build. The earlier dependency-image
preflight does not replace this complete source attempt. Historical reviews
remain bound to their own commits and inputs.

Next MG-107/064/065: correct the reproduced BinPAC bounds path, finish source/native and staged
Zeek/BinPAC/version/embedded SQLite verification, then runtime packaging, strict
metadata parity, complete compiled embedded SBOM and all advisory/release gates.
All retained P1/P2/provider/capture/remote/fresh-machine/independent requirements
remain. Current whole-app acceptance remains checkpoint79. No active runtime/
profile/CI/fixtures/app dependency locks, API/schema, private config, user data
or stash changes; no push, deployment, promotion or goal-completion claim.
