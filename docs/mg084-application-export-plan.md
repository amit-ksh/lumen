# MG-084-D2: application-export contract and security plan

Status: proposal only, blocked on explicit application-source disclosure approval.
Date: 2026-11-18. Base8722457; isolated branch codex/mg084-export-plan.
No application export endpoint, migration, configuration switch or new egress is
implemented. The existing fixture-only command and receiver remain unchanged.

## Current accepted evidence and ownership

[Checkpoint112](112-local-siem-receiver.md) records actual fixture delivery,
verified TLS/API-key authentication,201/create and409/replay with exact readback,
one stored document, private receipts, and denied overwrite/delete/foreign-index
operations. The old full-disk report is historical, not the current blocker.
Primary owns the receiver, credentials, storage, operational probes and MG-111/
R-033 image remediation. Do not provision a second receiver or repeat its scan.
The stock receiver's16 HIGH findings still fail the image gate; synthetic-only
operation and passing protocol checks do not waive it.

This plan extends [MG-084-D1](mg084-local-elasticsearch.md) and
[ADR-0041](adr/ADR-0041-local-network-metadata-adapters.md), not their permissions.
Trace: MG-084, FR-007/018/019/020, NFR-003/004/006/010/012, TH-005/011/013/015.
Read the [requirements](02-requirements-and-acceptance.md),
[privacy classification](11-privacy-data-classification.md),
[release policy](17-deployment-and-release.md) and
[retained roadmap](28-implementation-roadmap.md) with this proposal.

## Approval boundary

The approved source is the single packaged metadata-v1-normal fixture built by
scripts.siem_demo, using its fixed synthetic identities and synthetic receive
clock. Application NetworkEvent rows are a different disclosure source, even
though the database currently restricts them to registered synthetic fixtures.
Tenant/event IDs, source-session identifiers, actual stored receive clocks,
resolved device references and mapping/baseline revisions differ from the fixed
fixture. Those operational facts need a distinct review and explicit approval.
Existing CSV export permission and a valid SourceContext do not provide it.

Before implementing application-data delivery, the user must approve the precise
synthetic application source, metadata field classes, tenant, intended consumer,
destination/index, retention and access policy. The existing fixture key/index
must not be silently reused or broadened. No new destination, real traffic,
payload, patient data, AI provider or device action is proposed. Approval remains
pending; user absence and this plan's tests cannot satisfy it.

## Smallest proposed application contract after approval

Propose one analyst-initiated selected network-event operation, not an automatic
feed. A request contains only one event UUID. Tenant, sensor/source context,
format, destination, index, API key and permitted source class are server-side.
Reject query/body extras, arbitrary JSON/ECS bodies and caller-supplied URLs or
headers. Incidents, alerts, notes and bulk/filter exports need separate contracts;
MG-083 maps connection events and must not manufacture other ECS event types.
The final route/response schema and bounds must be reviewed before generation;
this document does not register a route or expand the existing CSV contract.

Reuse the existing modular API, current session/Origin/CSRF/analyst checks,
shared hash-only rate budgets, selected-event repository patterns and canonical
adapter. Selection must use the authenticated tenant and require every joined
source/sensor/segment/history row to agree through tenant-owned relations.
Wrong-tenant and missing IDs produce the same unavailable result, no partial
export. Validate supported fixture provenance from trusted stored/catalog facts.
Construct a closed CanonicalEvent projection explicitly: never serialize an ORM
record or forward EventSummary/CSV as canonical input. Preserve stored event and
receive clocks, stable fingerprint, exact counters, nullable values and original
identity revisions; do not renormalize a fixture with a new receive timestamp or
resolve identity against today's policy.

Keep existing to_ecs precision and16KiB limits. The UI must name the approved
receiver and sensitive metadata scope, identify the one selected event and
require an explicit action. Display investigative signals without compromise or
clinical-action claims. No browser destination editor or automatic retry.

## Transaction and irreversible-disclosure review

The current exports router uses the function-scoped Analyst transaction. Remote
I/O inside that handler would retain authorization/DB locks while waiting. The
existing ai.workflow preparation/finalization demonstrates releasing a short
authorized transaction before bounded external work; reuse that house pattern
rather than introduce an auth framework. Its semantics cannot simply be copied:
AI results can be withheld, but an already sent SIEM document cannot be recalled.

Before network I/O, authorize the exact source/destination/snapshot and commit a
minimized durable intent in the tenant audit chain. If selection, budget, intent
or commit fails, send nothing. After I/O, record verified/rejected/unverified
outcome in a short transaction; response loss may mean the receiver committed.
A session/role change while waiting must not erase the audit of an irreversible
send or grant the changed caller a fresh metadata response. Define trusted
completion ownership and authority-revocation semantics before adding any route.
Local private fixture receipts are not sufficient FR-018/NFR-012 application
audit. Do not turn the audit chain into a work queue or claim exactly-once send.

Use create-only identity scoped to tenant, approved destination and mapping
version. A409 requires exact source verification; a matching event UUID alone
is insufficient. Lost acknowledgements, mismatched existing source, concurrent
same-event calls, expired keys and final audit failure must remain explicit.
No broker/outbox/control plane is justified by this one-event proposal yet.
Any necessary durable delivery record needs a separately reviewed migration,
composite tenant references and a retention/deletion policy that does not pin
canonical events forever. Do not allocate a shared migration/ADR number here.

## Acceptance tests required before application delivery

| Boundary | Required evidence |
|---|---|
| Authority | Real PostgreSQL/API anonymous, viewer, expired/revoked/rotated session, role change, sensor bearer, Origin/CSRF and duplicate-header negatives |
| Ownership | Two actual tenants; foreign event, source, sensor, segment, mapping/baseline references; absence/foreign-parent equivalence |
| Contract | Single UUID, closed request, byte/count/rate bounds; no tenant/context/URL/index/key/body overrides |
| Facts | Stored clock/counter/null precision and original identity history; unsupported provenance and malformed canonical projection reject before egress |
| Transactions | Failed intent commit produces zero sends; authorization locks released during controlled remote delay; revoked authority cannot hide completion audit |
| Remote identity | Native approved receiver201,409 exact-source replay, mismatched-source failure, concurrent retry, timeout after remote commit and reconciliation |
| Audit | Tenant-bound intent/outcome pairing, failed final commit and lost HTTP response, no body/key/IP in logs/audit, existing chain verification retained |
| User flow | Explicit selected-event disclosure, accurate receiver/scope copy, denied/stale/uncertain states, no automatic retry; keyboard/mobile/Axe review |
| Release | Exact package/contracts/build, dependency/secret/image scans and SBOM, full native/browser/capacity/recovery and retained independent gates |

The added tests exercise only existing boundaries: the real operator CLI refuses
application IDs, tenant IDs, arbitrary receiver URLs and document files before
private configuration lookup; the existing CSV selection rejects SIEM authority
fields and hides supplied values in validation text. Receipt-intent failure sends
nothing; result-persistence failure after simulated readback never reports
success; transport failure emits no dummy key and persists unverified outcome.
Simulated HTTP is intentional unit coverage, not another live qualification.

## Independent increment evidence and next work

Inspected: AGENTS/skills; current primary state and checkpoint112 read-only;
requirements/privacy/threat/roadmap/ADR-0041; fixture sender/adapter/contracts;
CSV router/schema/service/tests; authenticated dependencies; AI workflow; private
file/ACL helpers and exact isolated Git/tool state. No primary source, services,
receiver, credential, volume, scanner, dependency or generated file is changed.
Actual verification on this isolated base:

- Combined sender, new disclosure-boundary, adapter and CSV contract tests:
 173 passed46.67s, zero failures/skips; JUnit is kept in the ignored local
 artifacts/mg084/export-plan-junit.xml. This includes all13 new boundary cases.
- Whole repository Python lint passes; formatting checks284 files unchanged.
- Strict typing of all runtime/scripts plus the new boundary file passes157
 source files. No ignore, weakened assertion or checker configuration change.
- All seven local proposal links resolve; no em dash is introduced. Exact changed
 scope is this proposal and tests/siem/test_disclosure_boundary.py only.
- The first sandboxed interpreter probe reported access denied loading Pydantic's
 native extension. Repeating the authorized checks with tool escalation succeeds;
 no interpreter, dependency, global credential or runtime setting is changed.
- Unchanged standard secret detectors/filters scan both changed text files with
 zero findings; no whole-repository secret-scan result is claimed.

Not rerun here: live receiver/image scans, application DB/native/browser/capacity,
production package/build, fresh-machine or independent gates. Primary owns actual
receiver/release work, and these two files change no runtime behavior or package
inputs. This finite unit/contract increment does not close those gates.

Next MG-084: review this source/field/consumer contract and the completion-audit
semantics, obtain genuine disclosure approval, then implement and qualify the
smallest approved application operation. Primary continues MG-111/R-033 and the
retained release gates. Neither task is complete because this plan exists.
