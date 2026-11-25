# ADR-0062 - Capture segment lifecycle (edit, archive, restore, revisions)

- Status - Accepted for local implementation ([checkpoint c024](../c024-capture-segment-lifecycle.md)). Extends [ADR-0013](ADR-0013-inventory-and-historical-static-identity.md) and [ADR-0031](ADR-0031-server-record-time-for-static-mappings.md); the device edit and archive pattern is reused unchanged in shape.
- Date - 2026-11-25.

## Context

Capture segments were create-and-read only. A mistyped name or an outdated declared scope could not be corrected, and a retired lab could not be taken out of the working lists. Static identity is historical: events, mappings, baselines and alerts bind to a segment by id, and the resolver picks the mapping revision effective at event time. Any change to segments must not disturb that.

## Decision

1. **Editable fields.** An administrator may change `name`, `description` (new, up to 500 characters) and the declared `capture_scope`. The `slug` is permanent. The declared scope is documentation text, not an address filter: nothing in attribution reads it, so editing it cannot move past attributions (a test pins this against the resolver).
2. **Optimistic concurrency.** `capture_segments.version` starts at 1 and rises with every edit, archive and restore. Each mutation carries the expected version; a stale value returns 409 `version_conflict` with a "refresh and review" message. Same as devices.
3. **Append-only revisions.** `capture_segment_revisions` stores one effective-dated row per version (change kind `created`, `updated`, `archived`, `restored`; name, description, scope, archived flag, rationale, actor, `effective_from`, `recorded_at`). Triggers refuse UPDATE, DELETE and TRUNCATE. The creation snapshot (version 1, actor null) is written lazily just before the first change, so a segment that was never changed has no revision rows and a legacy-schema insert from an older ORM shape stays valid. The lifecycle columns are server-defaulted for the same reason.
4. **Archive and restore.** `POST .../archive` and `POST .../restore` need the expected version and a 10 to 500 character rationale. `archived_at` and `archive_reason` obey the same consistency check as devices. Restore is allowed because archiving a segment is a visibility and intake decision, not a retirement of evidence.
5. **What an archived segment refuses.** New static mappings, new sensors (the only way a sensor takes a segment scope), new hardware bindings and new baseline revisions return 409 `segment_archived`. Edits are refused until restore. Existing sensors keep their segment and ingestion continues; archiving never stops or reconfigures a sensor, blocks traffic or changes a device (AGENTS.md: no enforcement or control actions). The NAC import preview resolves existing segments by slug and is unchanged.
6. **What stays readable.** Detail, revisions, mapping and event reads on an archived segment, and `GET /capture-segments?include_archived=true`. The default list hides archived segments so pickers offer only usable scopes.
7. **Audit.** `segment.updated` (with changed field names), `segment.archived` and `segment.restored`, each in the tenant audit chain with the request id. Rationale text is stored in the revision, not the audit metadata.
8. **API.** `PATCH /capture-segments/{id}`, `POST /capture-segments/{id}/archive`, `POST /capture-segments/{id}/restore`, `GET /capture-segments/{id}/revisions` (keyset by version). All mutations are administrator-only, CSRF- and Origin-checked and under the administrator mutation budget; every lookup is tenant scoped, so a foreign id is 404.
9. **Migration `0055_capture_segment_lifecycle`.** Adds the columns, constraints and revision table. Downgrade refuses while any revision row, archived segment or version above 1 exists.

## Consequences and limits

- Mapping and baseline reads still show the segment's current name; the as-created and intermediate names are in the revision history rather than snapshotted into each event.
- Restoring does not reopen anything automatically; an administrator re-adds what was refused during the archive.
- Revision rationale for edits is not collected (name, description and scope edits are descriptive); the audit event and actor identify who changed what.
- No segment erasure is added. Segments remain permanent under RESTRICT foreign keys.
