# c024 - Capture segment lifecycle (edit, archive, restore, revision history)

Local lab only, synthetic data only. Decision record: [ADR-0062](adr/ADR-0062-capture-segment-lifecycle.md). Migration `0052_capture_segment_lifecycle` (head was `0051_audit_anchors`). Branch `claude/segments`, built on `ef4e42d`.

## Built

- **Migration and model.** `capture_segments` gains `description`, `version`, `updated_at`, `archived_at`, `archive_reason`; new append-only `capture_segment_revisions` (UPDATE, DELETE and TRUNCATE refused by triggers). Downgrade refuses once any revision row, archived segment or version above 1 exists.
- **API (admin-only writes, tenant scoped, CSRF and Origin, admin mutation budget).** `PATCH /capture-segments/{id}` (expected version, name, description, declared scope), `POST .../archive` and `POST .../restore` (expected version and rationale), `GET .../revisions` (keyset by version, readable by every role). `GET /capture-segments` hides archived segments unless `include_archived=true`. A stale version is 409 `version_conflict` ("refresh and review"). Every mutation appends one revision and one audit event (`segment.updated`, `segment.archived`, `segment.restored`).
- **Rules.** An archived segment refuses new mappings, sensors, hardware bindings and baseline revisions (409 `segment_archived`) and refuses edits until restored. Reads and attribution are untouched; the resolver binds to segment ids and never reads the declared scope text, and a test pins that an edit and an archive leave the resolved device and mapping revision unchanged.
- **UI** (`segment-lifecycle.tsx`, `visibility.tsx`, styles in `pages.css`). On **Capture segments**: **Show archived** toggle, **Archived** badge with reason, per-card **Revision history** panel, and for admins only **Edit segment**, **Archive segment** (dialog with a required reason) and **Restore segment**. There is no separate segment detail page in this app; the card with its history panel is the detail view.
- **Contracts.** OpenAPI and generated client regenerated (183 operations, 171 browser). Pins in `apps/api/tests/test_openapi_contract.py` moved 179 to 183 and 167 to 171. Wire samples for all four new operations and the new list filter were added to `tests/integration/test_browser_wire_contracts.py`.
- **Docs.** ADR-0062, this checkpoint, and the segment paragraph of `docs/e2e-testing-guide.md` (it previously said segments were create-and-read).

## Legacy-schema compatibility

The lifecycle columns are server-defaulted and the model sets `eager_defaults=False`, so a segment INSERT from the current ORM is valid on a database stopped before 0052. The creation snapshot (revision 1) is written lazily at the first change for the same reason. A full segment SELECT is not valid at an old revision, so `tests/conftest.py::legacy_segment_reads` makes the producers that the legacy-upgrade helpers reproduce check segment existence only. It is applied in `original_demo_producer`, `window_support.legacy_input` and the two MG015 foundation tests.

## Tests added or changed

- `tests/integration/test_segment_lifecycle.py` (6): edit with revisions and stale 409, archive and restore with list filter and audit chain, refusals of new mapping and sensor while archived, historical attribution unchanged, admin-only and cross-tenant 404, append-only triggers and migration downgrade/upgrade.
- `tests/integration/test_inventory_api.py`: the four new operations join the shared sweeps (no auth, each role, CSRF and Origin, foreign tenant 404).
- `tests/integration/test_tenant_isolation_sweep.py` is generated from OpenAPI, so it covers the new routes without hand listing.
- `tests/app/segments.spec.ts` (desktop and mobile): admin edit, history, archive, show archived, restore; analyst and viewer see no write controls; axe clean and no horizontal scroll.
- `tests/client/identity.test.mts`, `sensor.test.mts`: segment fixtures gained the new fields.

## Verification (actually run, in `claude/segments`)

See the results block at the end of this file.

## Limits

- Imports (NAC preview) are not changed and do not refuse archived segments; they only resolve static identity for existing mappings.
- Edits carry no rationale, only the actor, time and changed field names.
- Likely merge conflicts with the program branch: `packages/contracts/openapi.json`, `apps/web/src/lib/api/generated/*`, `apps/api/tests/test_openapi_contract.py` (operation pins), `apps/api/src/mediguard_api/db.py` (`MIGRATION_HEAD`), `tests/integration/test_foundation.py` (table set), `tests/integration/test_browser_wire_contracts.py`, `apps/web/src/app/pages.css` and `docs/e2e-testing-guide.md`. Regenerate the contracts after merging rather than hand-resolving them.

## Results

- `pytest` (PostgreSQL 55441): `test_segment_lifecycle`, `test_inventory_api`, `test_inventory_constraints`, `test_tenant_isolation_sweep`, `test_audit_anchors` (1 skipped, needs the MinIO lab), `test_netsys_golden` (unchanged), `test_baseline_constraints`, `test_source_constraints`, `apps/api/tests/test_openapi_contract.py`, `test_inventory_contracts.py`: 124 passed, 1 skipped.
- Legacy-upgrade helpers: `test_foundation`, `test_failure_windows`, `test_source_completion`, `test_detection_worker`: 153 passed.
- `test_browser_wire_contracts`: 1 passed (covers every browser operation including the four new ones).
- `pnpm test:client`: 381 passed. `pnpm api:check` current (171 browser operations). `pnpm format:check` files touched are clean. `python scripts/mg.py lint` exit 0. `pnpm build` ok. `tsc --noEmit` on `apps/web` only reports the pre-existing `LayoutProps` generated-type error (`layout.tsx`), which the build's type generation resolves.
- Browser: `python -m scripts.app_e2e tests/app/segments.spec.ts`: 6 passed (desktop and mobile), axe clean. Other app specs were not re-run.
