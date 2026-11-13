# 88 - BinPAC quoted-literal bounds and native regression

Issues: MG-107/064/065; [ADR-0020](adr/ADR-0020-pinned-offline-zeek-profile.md).
After 498f87e. This qualifies the source correction and component regression;
full Zeek compilation/runtime/compiled SBOM/release acceptance remains open.

## Reproduction and scope

The exact pac_cstr.cc command from the configured source image d68ce279 fails
in 0.56 seconds under unchanged O3/DNDEBUG/Werror with stringop-overflow. The
constructor's raw buffer uses an int length/index and strips the last byte via
i-1, while its bounds/quote assertions disappear in release mode. A one-character
malformed compiler literal reproduces a heap-buffer underflow in an isolated
AddressSanitizer probe. The lexer normally supplies quoted tokens; this class-
level malformed-input result does not establish product exploitability or a CVE.
The original sanitizer reproduction uses O0 solely for diagnosis because the
production O3 command is rejected. No production optimization/warning downgrade
is applied. An initial combined sanitizer probe cannot link unrelated Expr RTTI;
AddressSanitizer is used for the component memory checks, without a UBSan claim.

The inspected callers are the BinPAC lexer/parser, expression and string-type
classes. No packet input, capture corpus or runtime medical-device action is
involved. Tests use ordinary synthetic compiler literals and the actual pinned
constructor, exception and formatting implementations, not replacement methods.

## Source correction and actual evidence

The maintained zero-context patch replaces manual buffer/index ownership with
a reserved std::string and bounded traversal of the quoted interior. It checks
quote/NUL/escape boundaries and raises the existing location-bearing Exception
for malformed literals. The escape decoder, public class layout/methods and
existing decoded C-string semantics, including decoded-zero truncation, remain.
RAII owns the temporary decoded storage on exception paths. No arbitrary lower
size limit or new parser feature flag is introduced.

Fourteen representative valid cases match the unmodified source in an O0/ASan
parity probe. They cover common/quote/backslash/unknown/octal/hex escapes, decoder
width behavior, decoded zero semantics and a 64 KiB literal. The candidate then
passes all fourteen valid and nine malformed cases over 32 rounds in both release
and AddressSanitizer execution with leak detection enabled. All three real source
units retain production O3/DNDEBUG/Werror; the driver keeps assertions enabled.
The exact formerly failing compile command passes with empty diagnostics.
NDEBUG compilation of the driver is rejected by its explicit guard.

The actual maintained recipe block also passes after applying the tracked patch
inside the configured build image. Applied source bytes equal candidate 79ada47f,
and the exact test/patch/recipe-block hashes are retained. The recipe uses owner
compile commands, separate test objects and both native modes before the full
Ninja build. Configuration, native checks and compilation/install have separate
RUN steps. No whole BinPAC/Zeek sanitizer coverage is inferred from this component
check. Original failures and all proof/log files remain artifacts/checkpoint88-*.

All 51 source/compiler/profile tests, Ruff/format, strict mypy and all 13 local
doctor/tool/config/API/web checks pass. The preparer includes 22 local inputs,
source lock 1699bcd5 and metadata 2a5c14a2. Archive 2e6c4e83 still contains the same
5,617 upstream compiler-text entries; the new patch/test are separate local inputs.
The source metadata records ten build patches without claiming a clean checkout.

## Full build continuation

Build session 89783 is terminal 1 at its final staging-version command. All 1,178
compile/link steps and DESTDIR installation pass, including the maintained
release/ASan/guard block and BinPAC executable. The final command omits the
staged libbinpac.so directory from LD_LIBRARY_PATH and exits 127. Preserve that
failure; the complete recipe remains unaccepted and no runtime is promoted.

The completed cached prefix exports image 605ccff2. Fresh non-root/read-only/
network-none probes reproduce exit 127 with the original library path, then
report Zeek 9.0.1/exit 0 with the staging library directory added. An initial
SQLite probe omits the staged builtin-plugin script search directory and fails;
the corrected path passes embedded SQLite 3.54.1 source identity, omitted
extensions and thread safety in private 16 MiB scratch. Its only stderr is the
expected termination-signal line from the test's terminate() call. These staged
probes do not substitute for runtime packaging or strict parity.

Context: artifacts/zeek-source-context-_al9o_fz.
Controller: artifacts/checkpoint88-build-source-binpac.py.
Log/proof: artifacts/checkpoint88-source-binpac-build.log and matching-proof.json.
Staged controller: artifacts/checkpoint88-staged-prefix.py; version/core SQLite
proof JSON records actual results. All cited handles are terminal. Next correct
the maintained staging-version command, verify the complete current recipe,
then finish installed provenance, runtime packaging and acceptance.

Next MG-107/064/065: finish actual full BinPAC/Zeek compilation, staged binary/
embedded SQLite/version and fresh native checks, then runtime packaging/strict
header parity, complete compiled embedded SBOM and all advisory/release gates.
MG-099 and every retained P1/P2/provider/capture/remote/fresh-machine/independent
requirement remain. Whole-app acceptance remains checkpoint79. Active runtime/
profile/CI/fixtures/app dependency locks, private configuration/data and user stash
are preserved. No promotion, push, deployment or application-completion claim.
