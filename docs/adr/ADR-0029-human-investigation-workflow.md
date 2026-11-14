# ADR-0029: Transactional human investigation workflow

- Status: Accepted design; implementation acceptance requires recorded evidence
- Date: 2026-11-06
- Issues: MG-054/094; FR-014/015/016/018/019; NFR-003/004/006/012
- Extends: ADR-0007/0009/0011/0017/0027/0028

Implement the full retained human backend before its light Hugeicons UI: manual
create/attach, immutable notes/history, assignment, status/resolution and explicit
reopen. Existing automatic network and sensor groups keep their own tables,
uniqueness and evidence refresh. Contact recovery never changes human disposition.

Add manual incidents and a typed FK-backed workflow registry, not free polymorphic
IDs. Registry PK is `(tenant_id, kind, id)` with exactly one matching owned FK to
network/sensor/manual parent. Compare with separate per-kind note/history tables:
the registry keeps shared transactional/version/idempotency semantics in one
module while preserving every real parent FK. Equal UUIDs across kinds remain
valid and distinct. Backfill only the registry from existing parent facts; never
fabricate past human actors/actions. Store a labelled initial state snapshot and
registration time as an explicit history anchor. Workers register newly created
automatic incidents in the same existing transaction; no predicate changes.

Manual incidents may attach owned network/sensor alerts, with real separate
composite FKs, without moving automatic membership. Cap links at 1000; identical
attachment conflicts without a second version/event. Create an empty case with
unknown derived severity, then attach through explicit versioned human actions.
Derive maximum severity from linked rule alerts only. Manual record/activity time
is not a network observation or sensor contact clock.

Current analyst/admin sessions may mutate; viewer is read-only. Enforce current
session/role, CSRF/Origin, owned typed parents and active same-tenant analyst/admin
assignees. Acquire existing tenant audit lock then parent row; require expected
human version on every edit, note and attachment. Every successful action increments
version and atomically records immutable receipt/history/audit and affected rows.
Reasoned status transitions are open↔under_review or either→resolved. Resolved
state changes only through explicit reasoned reopen→open. Other annotations and
assignment preserve current disposition. Reject redundant transitions/assignments.

Every write carries an operation UUID. Receipts are keyed by tenant/current actor/
operation, bound by domain-separated keyed digest to canonical action, typed
target and closed validated body. Replayed identical intent returns the original
bounded receipt before version checks; changed intent conflicts. No raw request,
cookie, key or unrestricted result JSON is stored. Receipt, history, author,
audit and related note/link references use real owned FKs. Current authority is
still required on retries. Return immutable acknowledgement and refetch current
state; never represent an old receipt as today's incident. Key rotation makes
old intent proofs unavailable rather than silently reapplying a write.

Notes/history are bounded plain text and selected human-state snapshots with
author IDs and bounded name snapshots, never packet/clinical input or arbitrary
DB rows. Escape at UI rendering; label human annotations and prohibit PHI in demo
guidance. No action tools or clinical advice is generated. History starts at the
explicit registration snapshot; earlier unknown actions remain unknown. Add typed
manual list/detail/membership and bounded notes/history/assignee reads. Cursors
remain actor/tenant/purpose/filter/parent bound; existing event bytes stay compatible.
Apply separate bounded write budgets and SQL deadlines. No mutation deletes history.

Acceptance: actual PostgreSQL prior/empty upgrade and preservation/drift; all-kind
and equal-UUID FK/role/tenant/CSRF/session/assignee negatives; concurrent versions,
identical/changed retries and response-loss recovery; audit/history/receipt/note/
link/commit failure rollback; original resolved status during later evidence and
sensor recovery; strict text/body/page/query limits and safe errors; complete
generated contract/real every-operation wire/client regression; browser/build/
security/native evidence and checkpoint commit. Full workflow UI, retained
P1/P2/release and existing external gates remain required; AI remains disabled.

## Explicit representation extension

[ADR-0039](ADR-0039-safe-formatted-investigation-notes.md) and
[checkpoint99](../99-safe-note-format-api.md) extend note source with a persisted
plain_text/markdown marker. Old notes and all human history/rationale remain
plain; no old content is reinterpreted. Plain canonical receipt encodings are
unchanged, while Markdown binds its representation. The original ownership,
versions, atomic writes, replay ordering and human-only disposition remain.
Actual formatted UI and all retained release requirements still need acceptance.
