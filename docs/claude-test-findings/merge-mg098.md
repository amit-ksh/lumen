# Merge of codex/mg098-volume into claude/program

- Merge commit: `4ff5356` (parents `d44324e` claude/program, `0d667d5` codex/mg098-volume). `main` (73d00b4) is an ancestor of both and was not touched.
- Worktree: `D:\personal\apps\mediguard\.claude\worktrees\program`.

## Migration renumbering

Codex keeps `0042_identity_retention_approval`, `0043_device_erasure`, `0044_audit_epoch_seal`. Ours moved up by three:

| Old | New |
|---|---|
| 0042_pcap_sources | 0045_pcap_sources (down_revision `0044_audit_epoch_seal`) |
| 0043_dns_observations | 0046_dns_observations |
| 0044_signal_alerts | 0047_signal_alerts |
| 0045_passive_identity | 0048_passive_identity |
| 0046_signal_evidence_retention | 0049_signal_evidence_retention |
| 0047_external_imports | 0050_external_imports |
| 0048_tenant_lifecycle | 0051_tenant_lifecycle |
| 0049_mfa_oidc | 0052_mfa_oidc |
| 0050_sensor_certificates | 0053_sensor_certificates |
| 0051_audit_anchors | 0054_audit_anchors |
| 0052_capture_segment_lifecycle | 0055_capture_segment_lifecycle |

Files, revision ids, down_revisions, `MIGRATION_HEAD`, the tests that downgrade to named revisions, ADRs, `c0NN` docs and `docs/claude-plans/*` were updated. The historical records under `docs/claude-test-findings/` keep the old ids. `alembic heads` returns `0055_capture_segment_lifecycle (head)` only.

## Conflict resolutions of note

- `retention/identity.py`: kept Codex's `erased` device state, approval discovery and erasure binding, plus our `dns_evidence`, `passive_identity` and `external_import` dependencies. Those three dependencies now also block device erasure in `_protected`, so it fails closed. `retained_dependencies` max_length is now 10, because the old limit of 9 was too small for our 10 literals.
- `audit/router.py`: registers both our `/audit/anchors` and Codex's epoch preview and seal routes. `alembic/env.py` imports both models.
- `imports/service.py`: Codex made `Device.asset_tag` nullable for erased devices, so tag lookup now skips null tags (mypy).
- Web: `useResource` keeps our `refetchInterval` parameter and adds Codex's `check` callback as the 6th parameter. The Audit page keeps our bento layout and adds `<AuditEpochPreview />` below it. Every CSS class in Codex's new components exists in our stylesheets.
- `test_worker_cli.py`: both sides fixed the same stale queue count; took Codex's constant-based version.
- `test_openapi_contract.py`: 191 operations, 179 browser (base 117/108; Codex +8, ours +66).
- `test_browser_wire_contracts.py`: both blocks kept (ours, then Codex's epoch seal).
- Test helpers: `legacy_segment_reads` also defers `devices.erasure_id` in `find_device`. `legacy_columns` handles a column listed last. MG015 strips `devices.erasure_id` on legacy INSERT. The foundation table set and the retention-storage historical tables and columns gained Codex's three tables, plus `capture_segment_revisions` and the segment lifecycle columns.
- Docs: `63-local-backup-and-restore.md` and `traceability-matrix.md` keep both sides. R-035 and ADR-0060 note the renumbered golden schema. No ADR clash: Codex only edited ADR-0034 and ADR-0045.

## Gates (real results)

| Gate | Result |
|---|---|
| `pnpm api:generate` / `pnpm api:check` | generated / current (179 browser operations) |
| `scripts/mg.py lint` (ruff, ruff format, mypy strict, web typecheck) | exit 0; mypy "no issues found in 289 source files" (after the imports fix) |
| `pnpm format:check` | all files pass |
| `pnpm test:client` | 391 pass, 0 fail |
| `pnpm build` | exit 0 |
| `apps/api/tests/test_openapi_contract.py` + `test_worker_cli.py` | 19 pass (after the count fix) |
| `tests/integration/test_foundation.py` (upgrade-from-empty, legacy upgrades) | 17 pass |
| `test_foundation` + `test_pcap_sources` + `test_retention_storage` | 63 pass, 2 fail before the helper fixes. MG015 then passed; see the open item for the other one |
| Full sequential pytest (b082c52, test DB on 56441, no other runner) | 1742 passed, 15 failed, 12 errors; all fixed (below) |

### Full sequential run at b082c52 and fixes

The test DB port 55441 is inside a Windows excluded range (55249-55648), so `.env.test` points at 56441. A single exclusive sequential run gave 1742 passed, 15 failed, 12 errors. Causes and fixes (no assertion weakened):

| Failure | Root cause | Fix |
|---|---|---|
| test_audit_epoch_seal_storage (4) | Tests expected the head to be Codex's 0044; our 0045-0055 sit above it. The ORM column list also includes columns our revisions add to `retention_policy_revisions`. | Downgrade to 0044 first through our revisions, then run Codex's 0044 -> 0043 round trip. The before/after row comparison selects the columns that exist at 0044. |
| test_baseline_constraints / test_source_constraints prior-seed (2) | The 0006/0007 seed helper INSERTs `devices.erasure_id` and reads segments with the current ORM. | Same `legacy_columns` and `legacy_segment_reads` treatment as MG015. |
| test_failure_windows / test_detection_worker legacy (2) | `legacy_input` (window_support) writes `devices` with the current ORM. | `legacy_columns` for `devices.erasure_id` and `capture_segments.updated_at` in `legacy_input`. |
| test_retention_storage and test_retention_eligibility round trips (2) | Real bug in our 0055 flow, not the migration: `create_segment` set `created_at` from the request clock and left `updated_at` to the server `now()`, while the 0055 upgrade backfills `updated_at = created_at`. | `create_segment` sets `updated_at=now`. Legacy-schema producers (foundation MG015 and 0005 test, `legacy_input`) strip `capture_segments.updated_at` through `legacy_columns`. |
| test_browser_wire_contracts (1) | Codex asserted one `positive_evidence_expiries` dependency; our scenario also expires evidence for each closed signal incident (the same table). | Expect `1 + len(signal_cases)`. |
| test_offhost_backup (3 failed, 12 errors) | Environment plus a hard-coded port: the test asserted port 55441, and `backup/pg.py` only allowed 55441-55449. Not MinIO: those tests use `FakeLockedBucket`. `test_real_minio_roundtrip` is skipped because `MEDIGUARD_TEST_MINIO_*` is not set, so the MinIO lab (19000) was not needed and was not started. | `SOURCE_PORTS`/`DRILL_PORTS` also allow 56441-56449 (main-checkout ports, 5432 and 55440 stay refused). The test checks the configured port against `pg.SOURCE_PORTS`. 31 pass, 1 skipped. |
| test_device_erasure_storage::round_trip_keeps_legacy_approval (1) | See open item below. | Test shim fixed for tables that did not exist at 0043; the assertion still fails. |

### Decision: pin the reviewed fields (owner, resolved)

Review commitments bind a pinned column list per table, so a later migration cannot silently change a digest. `identity_binding.PINS` now holds one `Pin(fields, later)` for every table the identity review hashes (45; `devices` keeps `DEVICE_REVIEW_V1_FIELDS`). `fields` are the columns at 0044 (or at creation for tables added after 0044). `later` maps columns added later to their default. A later column at its default adds nothing, so approvals issued on 0042-0044 still match. A later column with a non-default value is appended under `later`, so the digest changes and a fresh review is required (fail closed). New approvals use the same lists; the pinned constants are the version (no separate tag exists).

Enumerated by diffing every hashed table at 0044 and at head (test schema upgraded both ways): widened tables are `retention_policy_revisions` (dns/passive/external days), `capture_segments` (description, version, updated_at, archived_at, archive_reason; updated_at is default when equal to created_at), `baseline_revisions` (domain_count), `positive_evidence_expiries` (review_kind, review_family, review_incident_id, observation_count, positive_days, dns_days, identity_days) and `source_sessions` (pcap_sha256, zeek_runtime_digest). `devices` gained only `erasure_id` (0043). Tables created after 0044 (DNS, signal, passive identity, hardware binding and similar) have no legacy rows, so they are pinned at their current columns.

Other review hashes checked: the configuration review digest hashes the baseline publication view, which gained `approved_domains` (ADR-0047). `configuration._pinned_publication` leaves it out while empty and binds it once populated. The positive-evidence component digest and the positive erasure phase chain read explicit columns or tables our revisions did not widen (checked against `purge.PHASES`), so they are unchanged.

Tests: `test_every_hashed_column_is_pinned_or_a_default_checked_later_column` (every hashed table's columns at head must be in `fields` or `later`, so a future migration fails the test until pinned), `test_device_binding_fails_closed_when_a_later_column_leaves_its_default` (segments and policy), `test_configuration_publication_binding_ignores_empty_later_fields_only`, and the unchanged `test_device_erasure_round_trip_keeps_legacy_approval`. Run sequentially: device_erasure_storage, identity_retention_approval/recovery/ambiguous/erasure_plan/binding/review/policy, configuration_retention_approval/review, configuration_erasure_plan/storage, retention_recovery, baseline_api: 102 passed.

Memory note: runs were sequential, one pytest process at a time.

### Verification after the fixes

- The ten upgrade/downgrade-heavy files run together sequentially: 236 passed, 3 failed. Two failures (baseline and source prior-seed) were my `create_segment` change reaching the demo seed producer; fixed with `legacy_columns` and re-run (2 pass).
- Because `create_segment` changed, every other test file that downgrades or uses the legacy helpers (40 files) was run sequentially: 683 passed, 1 skipped (a lab-MinIO test). `test_offhost_backup`: 31 passed, 1 skipped. `test_browser_wire_contracts`: 1 passed.
- `test_device_erasure_round_trip_keeps_legacy_approval` now passes after the pinning decision above. ruff check and format, and mypy on the touched source files, are clean.
