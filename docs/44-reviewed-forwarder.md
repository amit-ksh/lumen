# 44 — Reviewed fixture forwarder and durable prefix

[Checkpoint69](69-forwarder-cli-process-recovery.md) extends the installed CLI
with a bounded loopback-only --api-port, default8000, for independently configured
local services. All existing private delivery/catalogue/state/transport boundaries
remain; persistent origin binding rejects changed ports before any request. Real
CLI process-crash/recovery acceptance is recorded there and in the state ledger;
this does not enable capture, arbitrary inputs or remote destinations.

## Scope and architecture

CP6 / Sprint 3, finite reviewed fixture MG-032/033/035/036/037/090 prerequisites
under [ADR-0023](adr/ADR-0023-reviewed-forwarder-and-durable-prefix.md),
[ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md),
[ADR-0021](adr/ADR-0021-durable-reviewed-metadata-batches.md) and
[ADR-0022](adr/ADR-0022-fixture-completion-and-final-watermark.md).
Full [roadmap commitments](28-implementation-roadmap.md) remain required.

`apps/forwarder` is a separately installable Python package depending only on
contracts, shared local runtime and the existing pinned HTTPX version. It does not
depend on the API, SQLAlchemy/database stack or OpenAI. Machine DTOs and the capture
diagnostics enum moved into `mediguard_contracts.machine`; API reexports preserve
imports and the complete 42-operation OpenAPI snapshot remains byte-identical.

Existing private-file/Windows ACL checks moved to `packages/runtime`; API imports
remain compatible and the ACL policy is unchanged. New private atomic checkpoint
and exclusive-owner primitives are shared rather than bypassing those checks.
Workspace/lock/task/CI discovery includes both new packages; versions of external
dependencies are unchanged. No API schema migration or data reset is needed.

## Runtime behavior

`python scripts/mg.py forwarder` replays the packaged `metadata-v1-normal` reviewed
fixture through its private working copy and current project-local synthetic
sensor credential. It accepts no arbitrary file, interface, packet or capture
argument. `--follow` on the package entry point waits for finite fixture completion;
it is not a live capture daemon. Intentional run UUIDs have separate local state
directories and registered source identity. All CLI errors are fixed safe codes.

Source registration uses immutable reviewed pins. Resume validates the existing
owned source rather than registering under another sensor silently. Existing
server completion is retrieved and verified, including full facts digest, allowing
a fresh local state to replay a previously completed source without a conflicting
completion key. Network authority still derives from the sensor bearer.

The bounded reader uses file device/inode identity and byte offsets, waits for LF
before decoding partial UTF-8, hashes oversized complete lines without retaining
them, and caps line/count/byte/input work. The normalizer now explicitly decodes
UTF-8 before JSON; binary alternate encodings are not accepted as Zeek JSONL.
Only parsed allowlisted metadata matching reviewed facts can be forwarded. No
unknown input field, malformed original row, packet data or patient traffic is sent.

Before sending, a private checkpoint stores a stable pending batch UUID and bounded
file ranges/hashes, never raw records. Responses must match source/batch IDs, exact
indices, counts, outcome shapes, field sets and bounded JSON. Only verified durable
ACKs or durably quarantined permanent errors advance the contiguous prefix. An
unknown transport/commit outcome retains the key; replay recovers the original
receipt and server deduplication. Input mutation after send is checked before
advancement. Unrecoverable pending input halts, retaining position.

413 responses split deterministically under child UUIDs. 429 and transient failures
use bounded exponential jitter; retry deadlines are persisted even before source
registration and survive restart. Long Retry-After stops active retries rather than
sleeping indefinitely or retrying early. Auth/authorization and permanent envelope/
conflict/contract errors halt immediately. Proxies and redirects are not trusted;
credentials never appear in paths, checkpoints, quarantine or logs.

Quarantine is idempotent and contains only generation/file identity, offset,
length, SHA-256 and a fixed reason. Its count and bytes are bounded; disk, flush,
replace or quota failure cannot claim advancement. One OS file lock owns each
state directory. Checkpoint files are flushed before replacement; Windows requests
same-directory REPLACE_EXISTING/WRITE_THROUGH and POSIX flushes the parent directory.
These are durability requests, not proof of hardware power-loss behavior.
[Microsoft's MoveFileExW documentation](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-movefileexw)
defines the Windows flags used.

Whole-file finite fixture rename/truncate/replay epochs reset the local file
position while retaining source identity and server event deduplication. Pending
renamed input can drain through eight explicit rotation suffixes. This does not
claim arbitrary continuous live rotation semantics or recovery after permanent
loss of unacknowledged input. Quarantine does not imply complete acceptance; only
an exact clean reviewed file and verified server completion acquire the final
watermark. Original source/receive/snapshot times remain unchanged.

Forwarder startup (and each 60 seconds while waiting) sends a durable idempotent
heartbeat reporting its version and fixture `not_applicable` capture state. Zeek
version, drops and unmeasured backlog remain unknown. Lost ACK recovery uses the
same heartbeat ID and cannot refresh old contact. Contact is not coverage.

## Inspection, corrections and observed verification

Read AGENTS/implementation/ingestion skills, state/roadmap, source/ingestion/clock
ADRs and sensor/checkpoint requirements. Inspected current Git, manifests/locks,
source/ingest/heartbeat contracts and services, private-file native ACL tests,
quality tasks/CI, real PostgreSQL fixtures and running services before coding.
Implemented shared boundaries first, then reader/state/transport/engine/CLI and
native filesystem/HTTP/PostgreSQL failure tests. Earlier migrations remain unchanged.

Targeted gates: **113 tests passed in 57.71s** across forwarder, contracts and native
private-file tests. The expanded forwarder PostgreSQL gate had **13 passes in
225.55s**; the additional persistent-429 restart case passed in **16.52s**. Separate
quota verification and final full results follow below. Tests cover partial UTF-8,
oversize/hash-only errors, durable exclusive ownership, flush/replace/collision,
response loss, auth halt, deterministic splitting, quarantine replay, source
completion recovery, full-file epochs and heartbeat ACK recovery.

The native task completed against the normal local API/PostgreSQL and repeated
successfully with the same source. An offline isolated wheel environment installed
the forwarder with reviewed fixture and native ACL resources, while proving API,
SQLAlchemy and OpenAI packages absent. All four package sdists/wheels build.

The client check caught a prior negative-type-test formatting issue: Prettier had
wrapped completion calls so two `@ts-expect-error` comments no longer targeted the
diagnostic line. Moved the comments directly above the invalid operation arguments;
Prettier leaves them stable and the post-format client/type gate passes. Browser
eligibility was not relaxed. Prior negative type evidence preceded that formatting
change; this checkpoint supplies the corrected final check.

No OpenAI key or cable credentials were accessed/used. The CLI reads only its
protected repository-local synthetic sensor bundle. External AI remains disabled.
The failed Zeek image scan and rejected payload-probe authorization remain gates.

## Final checkpoint evidence

Full Python regression: **601 passed in 1069.55s**, including **356 PostgreSQL
cases** and 245 non-PG cases; none skipped. Two follow-up tests were added after
that run's collection: native quarantine quota (**1 passed in 5.26s**) and CLI
argument redaction (included in the **28 transport/CLI passes in 1.04s**). Final
collection contains 603 cases, 356 PostgreSQL and 247 non-PG. These are separate
observed runs, not a claimed single 603-case execution.

Final Ruff check/format covers **139 files**, strict mypy **83 sources**. Web
lint/type/format, **48 client/session tests** with post-format negative types,
schema/client drift and production build pass. Both locked dependency audits
report no known vulnerabilities. Source scanning initially detected a deliberately
invalid Basic Auth test URL; the negative case now constructs ephemeral invalid
userinfo, preserving rejection coverage without a stored credential-shaped
literal. No scanner filter/detector was weakened.

Initial browser regression had **11 passes and one revocation-test timeout**: the
private UI was already removed before its refresh button could be clicked. The
test now permits that case only when the required sign-in heading is already
visible; it still requires sign-out and absence of private inventory text. Final
real-application desktop/mobile run: **12 passed in 46.1s**, with owned services,
schema and private files cleaned. No app authorization behavior was relaxed.

All four distributions build; the final forwarder wheel was rebuilt after CLI
argument-safety changes. Offline isolated installation proves API/SQLAlchemy/
OpenAI dependencies absent and exercises actual native private IO/ACL resource
loading from the installed wheel. Normal API restarted hidden as owned launcher
**13888**, using unchanged `0010_source_completion`. Repeated native forwarder
replay completes against that API and PostgreSQL. SQL confirms **one event, one
completion and two pending typed jobs** with valid audit and stable duplicate
receipts; source operations do not alter contact. Explicit forwarder heartbeat
does record real contact with fixture capture not applicable. All **13 doctor and
service checks pass**. No secret was printed/reset, migration rewritten or DB reset.

Final source checks: **323 text files scanned, zero findings**, **329 inventory
entries**, **60 distinct local Markdown targets exist**, and whitespace check
passes. Staged normalized bytes are compared with verified worktree bytes;
the relocated ACL script is compared with its original committed bytes. Remote CI,
fresh-machine acceptance, hardware fault/restore/capacity and complete application
acceptance remain unproven; the full objective is not marked complete.

## Remaining acceptance

Durable job leasing/evaluation, deterministic rules/evidence/alerts/incidents,
late-event/finalization convergence, complete scenarios/1,000-event capacity,
event/analyst/admin UI, backup/restore and release acceptance remain required.
The current one-record fixture is not a distinct-event throughput proof. Native
Zeek/live source lifecycle and continuous capture forwarding remain gated and
retained. No capture, enforcement, clinical action, push or deployment occurs.
The full goal remains active; next are MG-091/092 and the retained MG-031 scenarios.
