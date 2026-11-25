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
| Full chunked pytest | NOT COMPLETED, see below |

### Full pytest run: not valid

- The test DB port 55441 now falls inside a Windows excluded port range (55349-55448), so I could not bind it. I moved the test DB to 56441 in the ignored `.env.test` (backup in the session scratchpad). `docs/claude-program.md` still says 55441.
- The chunked run reached about 89 % of integration chunk 1 (41 files, `test_app_scenarios` ... `test_forwarder_storage`). It had about 20 `F` marks when Claude Code killed it for low memory (1.6 GB free). No failure summary was printed.
- During the run, a second pytest runner was active in the same worktree against the same test DB, writing to the same scratchpad `status.txt`. That runner was not started by this merge agent. Downgrade/upgrade tests from two processes on one database interfere, so these failures cannot be attributed to the merge. The concurrent runner's own lines (packages 137 pass, forwarder 56 pass, toplevel 284 pass/1 skip, api 1066 pass/1 skip) were not verified by this agent.
- Still needed: one exclusive chunked run (no other runner on 56441), including the alembic downgrade tests in `test_retention_storage`, `test_pcap_sources` and the other storage suites.

### Open item found

- `test_retention_storage.py::test_empty_rollback_and_prior_upgrade_preserve_old_rows_without_enabling_retention` still fails on `capture_segments.updated_at`. Introduced by S (0052, now 0055), not by this merge, after pinned 4ecbee3. `create_segment` sets `created_at` from the request clock and leaves `updated_at` to the server `now()`. The upgrade backfills `updated_at = created_at`, so a rollback plus re-upgrade does not round-trip. Fix candidates: set `updated_at=now` in `create_segment` with legacy-INSERT handling, or accept the backfill and record the decision. Not fixed here.
