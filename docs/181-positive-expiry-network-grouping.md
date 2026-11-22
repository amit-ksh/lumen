# Checkpoint 181 - Separate expired network alert groups from deliberate replays

[MG-066](22-issue-backlog.md) | [FR-012/014/018/019 and NFR-011](02-requirements-and-acceptance.md) | [ADR-0045](adr/ADR-0045-source-retention-state.md) | [ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md)

Schema `0035_network_grouping_expiry` keeps the original event-time grouping keys for network alerts and cases. Partial unique indexes enforce a single group open to new evidence for each key. Ordinary human resolution and investigation retirement leave grouping behavior in place. Only a separately approved positive-evidence expiry can close the group. The incident's marker requires that it is a retired network case in the exact approval. An alert marker requires both its original membership link and the same approval on that incident.

The detector looks up only groups open to new evidence. With a grouping closure seeded in a disposable lab, a deliberately new synthetic source can create a new alert and case for the same historical bucket. Subsequent new runs join that fresh group and normal duplicates remain idempotent. Older alert and case identities, counts, witnesses and historical recovery bindings are preserved. The historical recovery scan uses each group's exact membership to prevent evidence from later groups entering its digest. Direct and portable restore remain guarded until the verifier can prove positive expiry states.

The grouping change is internal. Schema 0035 keeps previous rows and references through an empty rollback and re-upgrade. Rollback refuses any positive-evidence approval or closed group. The shared developer demo still runs the separately approved schema 0030.

## Verification

- The initial real PostgreSQL replay reached grouping closure and demonstrated the missing fields in schema 0034. The first replay passed on schema 0035. The expanded test sends two deliberate new sources and duplicate batches into the same bucket. It verifies one fresh active case, four new matches, exact preservation of two old matches and their retirement proof, and rejection of wrong memberships and duplicate active groups.
- All 142 PostgreSQL storage, grouping, detection, window, investigation read, recovery and browser wire cases passed in 657.82 seconds. The run exposed a SQLAlchemy metadata ordering warning. The final migration and grouping rerun treated that warning as an error and passed all 14 cases in 94.60 seconds. The correction matches the migration's existing late foreign-key creation. Empty rollback and re-upgrade preserved prior rows and passed Alembic metadata comparison. Populated rollback refused before any changes.
- Four real desktop and mobile retention journeys passed in 34.4 seconds and the harness cleaned its owned services. OpenAPI and all 97 browser operations are current. Ruff, formatting of 356 files, strict typing of 178 sources and the pinned Next.js build passed. The final API wheel and source archive match all seven changed runtime modules and contain no private paths. The 18-path scan found zero secrets and verified all 18 changed local Markdown links.
- The approved shared demo at `73d00b4` returned HTTP 200 for the dashboard and API readiness. This checkpoint exercised a seeded approval in the disposable lab. The administrator operation, source fences and physical expiry recovery remain open.

## Next MG-066 increment

Connect the typed administrator approval to the exact review, source members and closure in one tenant-writer transaction. The sequence is audit append, durable approval and membership, then network incident and alert closure. Fence the original source IDs across registration, ingest, completion, worker and evidence reads so later writes cannot repopulate the approved group. The next recovery format must detect missing, contradictory or reordered approval facts and bind the preserved grouping identities before any bounded physical cleanup is enabled.
