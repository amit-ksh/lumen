# ADR-0016: Immutable scoped baseline publication

- Status: Accepted; local server/data-phase implementation and [evidence](../37-baseline-publication.md); UI/ingestion/detection acceptance pending
- Date: 2026-11-05

- UI implementation note (2026-11-06): [checkpoint 54](../54-baseline-approval-workspace.md)
  implements full draft/review/publication/retirement and actual browser gates.
  The original immutable/version/tenant/time/snapshot decisions below remain;
  full release, independent review and retained features are still required.
- Issues: MG-040/055/094; FR-009/014/018/019; extends ADR-0009/0013/0015

One baseline container belongs to tenant + device + capture segment and has a monotonic publication version. Every admin approval publishes a complete immutable snapshot: state, owner, approval actor, rationale, recorded/effective UTC times, approved peers and service tuples. Inputs require both peer and service arrays explicitly, bounded to 100 each. They may be empty by explicit approval; an empty active policy differs from no configuration. Retired snapshots must contain no policy entries. No automatic learning, device action or AI approval exists.

Full snapshots preserve peer/service add, edit and removal by publishing a new version. The earlier conceptual direct peer PATCH/DELETE routes are replaced by revision publication, not destructive history changes. UI editing will work on a draft and publish the complete reviewed policy. The exact current OpenAPI routes are authoritative. Read-only observed peers remain a separate ingestion-derived surface, not configured peers masquerading as observations.

Peer addresses are explicit host IPs, with optional label and same-tenant inventory annotation; the annotation never infers a future address or hardware identity. Services store optional peer scope, transport, nullable port and optional configured service label. A scoped service must reference a peer in the same snapshot; null scope is an explicit device-wide approval. TCP/UDP require an explicit port; ICMP/unknown have no port and represent explicit protocol-only policy. Configured labels are not observed application telemetry. Port/transport predicates remain independent of nullable observed service; actual rules are implemented/versioned in their own increment. Duplicate peer addresses or identical scoped service tuples are rejected, including NULL-valued tuples. Initial synthetic policy uses peer-scoped tuples to avoid implicitly approving one peer's port for every other peer.

Publication requires expected version (zero for initial configuration), an active same-tenant owner and unarchived device. Ordinary approvals cannot start before server time. Future scheduling and cancellation use the highest publication version whose start <= evaluation time, then apply state/exclusive end. Never filter state/end before selecting that version: an expired/retired revision must not resurrect an old policy. Device archive excludes policy at/after archive time and preserves earlier history. Missing/not-yet-effective/expired/retired configuration is a gap, not blanket anomalies.

All current user roles read approved configuration/history, bounded headers and full revision detail. Only admin publishes/retires, with session/Origin/CSRF, shared mutation budget, tenant predicates, optimistic conflicts and atomic audit. Composite FKs cover baseline device/segment, revision parent/owner/approver, peer revision and optional peer device, service revision. Deletes are RESTRICT. Immutability is the application interface, not assurance against privileged SQL rewrite. Snapshot counts are derived server-side; no client authority/count/hash override is accepted.

Initial synthetic policies are a separate `baseline-v1` seed phase under the existing advisory lock/bundle binding. Only an untouched initial demo inventory with no existing baselines may receive that phase; otherwise fail closed, never overwrite operator policy. The complete phase writes three stable baseline/revision IDs atomically, using explicit synthetic epoch and logical demo administrator. Repeats verify identities, preserve later edits/retirement, and reuse the original credential bundle. No secrets, events, alerts or capture are generated. Normal HTTP cannot request that synthetic backdating path.

Required proof: empty/prior migration/drift; current role/tenant/parent/CSRF matrix; full snapshots/counts/duplicate NULL constraints; exact time/history/no-resurrection/scheduling/cancel/archive behavior; owner/peer foreign references; concurrent publish and commit/audit rollback; safe synthetic phase/repeat/conflict without credential changes; full existing gates. Ingestion will later persist exact revision references; detectors/UI/independent deployment review remain pending.

Constraint references: [PostgreSQL unique/NULL semantics](https://www.postgresql.org/docs/18/ddl-constraints.html#DDL-CONSTRAINTS-UNIQUE-CONSTRAINTS), [SQLAlchemy PostgreSQL dialect](https://docs.sqlalchemy.org/en/21/dialects/postgresql.html). Verified against the pinned PostgreSQL/SQLAlchemy versions with actual migration/constraint tests before acceptance.
