# ADR-0038: Private saved monitoring filters

- Status: Accepted; server locally verified in [checkpoint97](../97-private-saved-filter-api.md); browser implementation/evidence in [checkpoint98](../98-private-saved-filter-ui.md)
- Issues: MG-097, FR-015/019, NFR-002/005/006/007/012
- Extends: ADR-0007/0012/0017/0030/0037

Users save named event, alert or incident filter predicates within their own
authenticated tenant/user/resource scope. Each resource permits 50 saved filters
per user. Names are unique in that scope after NFC normalization/trim, case
sensitive. They are private, with no administrator override, sharing, background
execution, cached results or clinical/device action. Event preferences retain
analyst/admin access; viewer alert/incident preferences remain available.

Reuse the existing validated resource filters, excluding page limits/cursors.
Store schema version 1 and canonical bounded JSON. Reject unknown keys, malformed
references/times/ports, wrong alert kinds and foreign reference parents. Absolute
time predicates remain absolute; a saved filter does not freeze data or coverage.
Existing list cursor serialization order and absent-port compatibility must stay
unchanged when extracting shared filter contracts.

Add tenant/owner composite FKs, bounded JSON/name/version checks, scoped name
uniqueness and indexes through migration0019. GET list/detail, POST create,
PATCH whole replacement with expected version, DELETE with expected version.
Resource is immutable. Updates with no content change preserve version/audit;
stale/conflicting writes fail. Successful deletion removes stored predicates;
minimized transactional audit retains only changed field names and the resource
reference. Existing historical audit encoding/projections stay unchanged.

Current cookie/Origin/CSRF/tenant/user/role authority applies to every operation.
Use 8 KiB pre-parse bodies, three-second SQL/one-second lock deadlines and existing
bounded read budgets plus dedicated write budgets. Authenticated write user locks
serialize per-user quota/name/version changes. Never trust body tenant/owner.
No automatic mutation retries: duplicate names conflict and uncertain creates/
updates/deletes require fresh owned review. Server-generated UUIDs prevent stale
client create IDs from resurrecting deleted resources.

Checkpoint97 implements contracts/storage/API and real database/security/wire
acceptance first. Checkpoint98 supplies light Hugeicons save/apply/update/delete
controls, explicit scope reset and fresh receipt/lifecycle/role checks, keyboard/
Axe and actual browser persistence across reload. Its strict predicate comparison
preserves port zero, UUID/address equivalence, timestamp offsets and all six
fractional digits. Result focus and the stable resource/session uncertainty
barrier persist across editor resets. Actual terminal acceptance belongs in the
checkpoint/state ledger. Richer safe notes remain a separate retained MG-097
increment, and all CP9/CP10/P1/P2 gates remain.

Test empty/prior upgrades and refused nonempty downgrade; role/tenant/same-tenant
foreign-owner and parent negatives; no cursor persistence, quota/concurrency,
version/no-op/duplicate/rollback/deletion, corruption and minimized audit; unchanged
cursor binding, strict generated operation/wire coverage, source scans and build.
No new dependency, external AI, additional collection or production data.
