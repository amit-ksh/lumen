# Checkpoint 123 - Source retention Settings

MG-066 and NFR-011. Base 223aabf on codex/mg066-retention.
[Lifecycle plan](mg066-retention-plan.md),
[ADR-0045](adr/ADR-0045-source-retention-state.md) and
[Interface specification](18-ui-design.md).

The light Settings workflow shows the reviewed retention period, provenance
and current policy version. Its separate synthetic-source list uses a bounded
cursor and independent eligibility reads. Operators see evidence pins, missing
work, disabled policy, eligible age and recorded expiry. Policy changes, source
expiry and retry each have their own visible review and consent.

Approval identifies one source and completion and explains that a successful
write immediately and permanently expires that source for reads and replay.
An approved run retains its original policy after a later policy change. Run
status displays the linked ID, version, current phase, safe failure, availability
and nine observed counts. The browser keeps count and revision strings precise
beyond JavaScript's safe integer range. It verifies current tenant and exact
resource identity before using acknowledgements. A lost approval is reconciled
by reading the original run ID with no replay of the mutation.

The 40px outline Hugeicon and light palette reuse the existing Settings layout.
Keyboard focus moves to the reviewed details and returns to the source list.
The reference mockup adds a clearly labelled retention example using its
existing palette and icon assets.

## Evidence

The owned browser harness accepts the optional --retention-scenarios flag.
It uses approved synthetic fixtures and test-only proof clocks inside a
disposable PostgreSQL schema. Separate desktop and mobile sources have
real completion and terminal detection work. The harness also prepares
real approved runs, sets the documented attempt-limit fixture and exercises
the worker failure branch. Browser sessions perform the actual policy,
expiry, status and retry requests. The developer database is outside this
test scope.

Run the isolated suite with

```text
python -m scripts.app_e2e --retention-scenarios tests/app/retention.spec.ts
```

The final browser gate passes 8 retention journeys and 20 existing
Settings journeys across desktop and mobile. It checks actual policy changes,
a competing version, evidence protection, an intentionally lost approval
response, current retry version, availability, keyboard focus, Axe and
viewport containment. Both disposable schemas and browser delivery files were
cleaned. The retention worker's completed purge and counts are also covered by
the affected native cases. All 33 native tests pass in 119.97 seconds.
The 342 client tests include matching authority and exact run
receipts, cursor and selection checks, and precision above the safe integer
range.

Python lint and formatting for 306 files, strict typing of 165 sources,
Prettier, ESLint, TypeScript, both contract checks and the pinned production web
build pass. The first compile caught use of bigint literals below an ES2020
target and overly narrow review inference. Uses of the BigInt constructor and
explicit review types preserve the pinned target. The first strict Python pass
called out an inferred two-element tuple in the test harness. The annotation
now permits the optional fixtures. The changed-source scan found zero secrets
across 11 files. Actual logs are under artifacts/checkpoint123-*.

The developer API had no listener on its configured port during the readiness
check. Starting the existing entry point restored both health endpoints to
HTTP200 on the accepted schema. The final doctor passes all 13 checks. The
dashboard, existing detection worker and three Docker containers remained
running. This checkpoint keeps the migration and source-retention rollout in
the isolated branch. Dependency advisory, coordinated rehearsal and full
release acceptance remain open.

## Next

Run a coordinated upgrade, guarded rollback, backup/restore, replay, worker
and browser rehearsal for the source-retention deployment. Continue later
MG-066 entity policies and the MG-075/084/099/107/109/111 and full release gates.
