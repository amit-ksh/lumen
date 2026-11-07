# ADR-0031: Server record time for immediate static mapping approvals

- Status: Accepted; locally verified in checkpoint 55
- Date: 2026-11-06
- Issues: MG-023/094; FR-008/014/018/019; extends ADR-0013/0016/0018

Mapping create/publication currently requires an explicit effective start.
Copying a client clock for immediate approval races transport and server time;
the service correctly rejects it as backdated. The UI needs an immediate option
without trusting a client timestamp or guessing a future delay.

Allow omitted or null `effective_from` only in MappingCreate/MappingPublish.
Resolve it to the authoritative server record time already passed to the domain
service; persist that concrete aware timestamp, never null, in the immutable
revision. Recorded time and the default effective start are the same sampled
server value, not a network arrival or commit-latency measurement. Existing
explicit timezone-aware starts still normalize to UTC and cannot precede that
server reference. Validate exclusive end after resolving the start; a default
start cannot bypass expiry validation. Keep malformed/naive/numeric input and
body authority overrides rejected. This is additive input optionality, not a
change to stored history, response projections, source time or rule versions.

Reject a server reference earlier than the owning device creation and, for
publication, the mapping creation or previous revision record time. Such a clock
condition is safely unavailable, not a new effective approval. Tenant/role/
Origin/CSRF/version/budget/audit/transaction gates remain unchanged. Explicit
future scheduling, cancellation, retirement, exclusive expiry and source-time
selection without resurrection retain ADR-0013 behavior. No migration, backfill
or replay is needed; seeded and historical explicit timestamps stay identical.

Required evidence: omitted/null create and publish bind exact stored start to
record time under advancing clocks; invalid resolved intervals/clock regression
leave no partial mapping/revision/audit; explicit future/backdating and original
history remain; every current authority/tenant/version guard and full existing
regression pass. Regenerate OpenAPI/client; all prior response schemas/wire
samples remain unchanged. The UI reviews scope/confidence/time/rationale and
does not automatically retry unknown outcomes or infer current event attribution
from publication state. No new data class, egress, capture or device action.
