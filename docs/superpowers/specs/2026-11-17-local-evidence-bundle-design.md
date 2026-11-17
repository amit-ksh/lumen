# Local evidence bundle design

Date: 17 November 2026. Issue MG-070; checkpoint104. Base d8d0fd3.

## Intent and boundaries

Provide one bounded authenticated backend-generated evidence bundle for an incident,
including complete selected original detection witnesses and explicit sampling.
Keep all retained MG-071-075 provider, validator, injection and human-review UX
commitments. This increment uses no provider, credentials, external network or AI
feature flag. AI_ENABLED=true remains rejected. Agentless synthetic metadata only;
no device control, clinical advice, payload or PHI. FR-014, docs/13-ai-safety.md and
ADR-0005/0008/0009/0025 remain binding. No migration or dependency change.

## Approaches and decision

Forwarding existing DTOs is rejected because it includes raw identifiers and human
text. A separate repeatable-read connection was considered, but source review shows
all positive detection writes, gap recovery and incident mutations use the tenant
head lock that conflicts with the existing authenticated GET. Reuse one authenticated
transaction and the existing selected-evidence helpers. Keep its tenant/head/session/
user locks through function-scoped completion. Verify actual writer/revocation
ordering. No second connection, new isolation policy or authorization implementation.
An arbitrary privileged writer bypassing the application locking protocol is not
covered by this ordering guarantee; content SHA256 does not establish provenance.

## Interface and data flow

GET /api/v1/incidents/{incident_id}/evidence-bundle?kind=manual|network|sensor.
All current incident-reader roles, including viewer, may read this minimized
bundle and local citation navigation. Viewer raw event access remains forbidden.
Reuse IncidentTypeQuery, incident_detail, members(limit=5), evidence(limit=3) and
snapshots(limit=3) with the same authenticated scope and transaction.
Reject extra/duplicate query parameters and GET bodies through existing boundaries.
Nonexistent/foreign incident is404, malformed request422, unavailable evidence503,
unauthenticated401 and dedicated budgets429. Never expose SQL or rejected inputs.

EvidenceBundle separates minimized_evidence from local_references. Only the former
may be considered for a future separately reviewed provider. No raw addresses,
UUIDs, names, human notes/title/summary/rationale/assignee, counters, ORM dumps,
session or credential enters minimized facts. Local references contain only typed
record UUIDs and legitimate alert parents; they confer no authorization.

Use the existing SessionProofs root key with dedicated HMAC purpose
ai-evidence-ref-v1 and canonical [tenant,caseKind,caseId,resourceTag,originalKey].
Include network/sensor kind in alert identities even when UUIDs collide. Seventeen
closed resource tags; full256-bit hexadecimal aliases stable only within a typed
case/tenant/key. Key rotation invalidates aliases. Canonical sorted compact UTF-8
SHA256 covers minimized facts only, excluding prepared_at; this is content identity,
not independent provenance or tamper protection against a database administrator.

## Facts and bounds

Select5 alerts,3 match evaluations and3 original failure snapshots per alert.
Keep each selected snapshot's original anchor and all5 original witnesses; an
anchor may be outside its five witnesses when count exceeds5. Add original anchor
evaluations absent from the match page. Totals are source counts, sampling truthful.
Flat bounds:5 alerts,30 matches,105 events,15 windows,5 episodes,161 local refs.
Whole serialized UTF-8 response <=262144 bytes. Extra fields/coercions, invalid
reference graphs, conflicting duplicate facts, missing evidence and inconsistent
sample/cursor/count relations fail closed. Empty manual cases remain valid.

Keep severity/evidence/identity confidence distinct; source, receipt, snapshot,
detection and preparation times distinct; original mapping/baseline revision
references; source/capture/time-quality labels and fixed rule/version/digest and
reason semantics. NET-003 requires original source/device/peer/port/TCP/S0-or-REJ/
60-second/active-captured-policy witness predicate. SYS-001 retains original server
receipt basis, strict >180-second threshold, exact signed63-bit receipt strings,
recovery and capture declaration semantics. No inferred process/clinical facts.

## Operational and acceptance gates

Reuse consume_budgets with10/user/minute,100/tenant/minute, separate from normal
investigation reads. Route-local transaction_timeout5s plus existing statement3s/authorization lock1s;
no domain or audit writes. The existing separately committed budget finishes first. Test actual
multi-statement cancellation and healthy next request; do not infer cancellation
from a sleeping mock or change global server settings. Auth and budget transactions
retain existing limits;5s bounds composition transaction after timer enablement, not the entire HTTP exchange.

Tracked tests must first fail against missing installed modules/route/purpose.
Reuse119 already red-green scratch cases after adapting imports, plus real HTTP/PG
roles/kinds, empty/mixed/sampled cases, tenant/revocation, stable aliases, omitted
injection text, all original windows, corrupt relations, byte/count limits, budgets,
concurrent application-writer ordering/current authority, deadline and pooled recovery.
Verify no domain/audit mutation and no provider use. Generate OpenAPI/browser
contracts only with maintained generators, prove wire and client acceptance, run
relevant regressions, package and production build. Record actual failures and
skips; no release claim from scoped gates. Commit accepted checkpoints, no push.

## Routine decisions and rollback

User requests autonomous decisions without questions. Existing feature authorization
covers this local design and inline implementation; it does not waive external
provider/data/region/retention or release approvals. Rollback removes route and
modules, regenerates contracts, and leaves stored data unchanged. No stored bundle
or key is introduced. Independent MG-083 work stays in its other chat.

## Builder-check rulings

One fresh read-only builder review: no user-only boundary decision. Corrected the
independent-positive-worker assumption by inspecting worker._exclusive_scope and
complete; single existing transaction is sufficient for application writer ordering.
Validate persisted selected snapshot evaluation reason, original eligible admissions,
and anchor membership when count is exactly5 before composing; preserve valid count>5
anchor outside witnesses. Add actual failing shared-route and graph tests first.
Query-only GET must reject actual nonempty bodies, including chunked requests; the
shared boundary alone does not reject valid JSON bodies. Dedicated budget checks
must not also consume normal investigation budget. Minimized connection states use
closed documented Zeek labels, null stays null, other legal source labels become
explicit unrecognized; original DTO remains unchanged.

Primary references:
[PostgreSQL18 timeout](https://www.postgresql.org/docs/18/runtime-config-client.html#GUC-TRANSACTION-TIMEOUT),
[Zeek connection states](https://docs.zeek.org/en/lts/scripts/base/protocols/conn/main.zeek.html#type-Conn::Info).


Rollback of the optional local bundle must retain the shared selected-evidence
integrity fixes. Disable/remove only the new route/consumer/modules as appropriate
and regenerate its public contracts; preserve original admission, reason, time and
pinned-revision guards in existing investigation reads. Reverting the whole change
would restore known evidence-integrity defects. No stored bundle or schema needs
conversion. The unused additional proof purpose is harmless to existing sessions.
