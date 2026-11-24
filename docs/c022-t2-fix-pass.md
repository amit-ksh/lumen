# c022: T2 fix pass

Scope: the backlog in `docs/claude-test-findings/t2-backlog.md` and the pinned run `pinned-cdb4f10.md`. No product boundary, ADR or migration changed. Per-item outcome, SHAs and the gate table are in `docs/claude-test-findings/t2-results.md`.

## What changed

- **Contract pins** (A1-A3, B1): OpenAPI operation counts and classification, 410 documentation, worker queue cycle, and wire samples for every browser operation added by F1c to F11.
- **Upgrade tests** (A4-A6, P1): legacy-schema fixtures write rows the way the old schema allowed; historical snapshots exclude later tables, columns and rules. These had drifted since migrations 0040 to 0050 added columns the current ORM writes.
- **Harness** (A7, B2-B4, P3, P5): per-worktree ports and env, unique names, a seed-independent retention spec, derived counts, read-window waits, animation settling before axe.
- **Product** (B8, B11): in-place session re-verification on focus; balanced Settings columns.
- **Build and docs** (B5-B7, B10, B12, G1): lint, a regenerated lock, a MinIO pin at least 14 days old, plan and guide corrections.

## Decisions

- B9 is React StrictMode in development only; no change.
- B10 needs a product decision; segments remain create-and-read.
- B8 is a deliberate relaxation of one hiding transition (focus without hide). Identity change, 401, 403 and failures still clear private state first; `refresh()` semantics and their tests are unchanged.

## Limits

See "Open" in t2-results.md: the full integration suite was not re-run end to end, and the MinIO lab flow was not re-run against the new image.
