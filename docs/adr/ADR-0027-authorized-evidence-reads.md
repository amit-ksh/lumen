# ADR-0027: Authorized evidence reads and typed investigation references

- Status: Accepted; normalized-event prerequisite verified in checkpoint 48;
  dependent investigation workflow remains required
- Date: 2026-11-05
- Issues: MG-053/054/094, FR-007/008/014/015/019, NFR-003/004/006
- Extends: ADR-0007, ADR-0009, ADR-0017, ADR-0026

Implement the evidence prerequisite in reviewable increments: normalized event
reads, then unified network/sensor alert and incident evidence, then full human
workflow and the real light Hugeicons screens. No existing roadmap feature is
removed. Manual incident create/attach, notes/history, assignment, resolution and
explicit reopen remain MG-054/094 requirements; automatic grouping alone cannot
satisfy them.

Viewer reads approved summaries/alerts/incidents. Analyst/admin additionally read
normalized network metadata. Enforce this in server dependencies and every
tenant-owned query, independently of browser operation eligibility. Machine
bearers confer no browser authority. Event views expose an explicit allowlist,
never accepted credential references, token/hash/lease data or original input.
These are normalized metadata, not original raw Zeek JSON or packet payload.

Preserve observed, received and snapshot times independently, with original
identity/mapping/baseline references and ambiguity. Do not re-resolve historical
events against today's configuration. Details bound candidate history to the
stored maximum and fail safely when required references are incomplete. Encode
int64 counters and exact decimal milliseconds as bounded decimal strings so the
browser cannot round them. Unknown values remain null; service is not inferred.

Event lists order by immutable observed time and UUID, descending. Add the
tenant/time/UUID index through migration. Limit pages to 100; validate a closed
filter model, timezone-aware ISO times and half-open time intervals. Reject
submicrosecond precision rather than silently truncating a search boundary. The
same bounded timestamp shape is present in the generated browser validators.
Reject duplicate and unknown query parameters. HMAC cursors bind the position to the
current tenant/user, purpose and canonical filters; changing page size is allowed.
Cursors are not credentials, do not grant access, and become invalid on key
rotation. Recheck current role/session on every page. Concurrent ingestion means
this is a live keyset traversal, not a repeatable database snapshot; refresh to
see new observations before the last position.

Metadata reads apply a transaction-local three-second PostgreSQL statement
deadline. A cancelled query returns the existing safe 503 and rolls back;
the deadline cannot leak into another pooled transaction. This bounds an
individual search statement, not a promised whole-request or capacity SLA.

Use the existing session key with a separate cursor domain, not another secret.
Bound parsing/signing and reject malformed/tampered/foreign/filter-mismatched
cursors with value-free errors. Rate-limit authorized raw metadata reads using
existing hash-only budgets. No domain/audit mutation is performed by reading an
event; infrastructure rate counters are intentionally updated. No external AI,
capture, file import, export or control capability is introduced.

Separate network and sensor tables can contain equal UUIDs. Future unified
alert/incident details and nested evidence must use an explicit typed reference
or a tested canonical registry, never first-match lookup. Preserve original
NET-003 positive snapshots/witnesses and sensor receipt/recovery facts. Viewer
summaries must not indirectly expose analyst-only raw metadata.

Before implementing manual workflow, select and test an additive model that
preserves automatic membership and existing human disposition/history. Compare
typed manual investigations with a canonical registry; use real composite FKs,
bounded immutable notes/history and idempotent mutation receipts. Do not weaken
grouping constraints or use unconstrained polymorphic IDs to save effort.

Acceptance requires real PostgreSQL role/tenant/object/filter/cursor/ordering/
precision/history/limit/rate/response tests, migration preservation/model drift,
generated schema/client classification and runtime validation, existing browser
and regression gates, native API proof and checkpoint documentation. Capacity,
complete workflows/UI, retained P1/P2 and release gates remain in the roadmap.


[Checkpoint 48](../48-normalized-event-read-api.md) records 794 passing Python
cases (490 PostgreSQL), 53 client tests, all-35-operation real wire validation,
12 application browser cases and native preservation/read proof. This verifies
the event-read prerequisite, not complete investigation or production acceptance.
