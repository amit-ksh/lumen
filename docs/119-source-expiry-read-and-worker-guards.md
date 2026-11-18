# Checkpoint 119 - Source expiry across reads and workers

MG-066, NFR-011, FR-006/007/014/018/019 and NFR-003/004/006/012.
Implemented on the retention branch after `f2af5fd`.
[Retention plan](mg066-retention-plan.md) and
[ADR-0045](adr/ADR-0045-source-retention-state.md).

## Behavior

One tenant/source predicate checks for a persisted retention run in any state.
Event list and detail reads, dashboard event counts and times, observed peer
groups and event CSV selection apply it in SQL before pagination, counting or
projection. The event detail returns the ordinary unavailable record response.
A mixed export containing an expired event fails as a whole before receipt or
audit creation. Authorized active sources and unrelated tenants retain their
ordinary results.

Positive investigation evidence applies the predicate before matching the
stored evidence counts. A positive alert that references a fenced source
violates the retention eligibility invariant. Evidence and failure snapshots
return the established evidence-unavailable response when stored match coverage
cannot be verified. Snapshot foreign keys bind both anchor and witnesses to
the same source. The local evidence bundle and assistance preparation reuse
those readers. Existing alert and audit history remains historical.

Claims exclude fenced source dispatch jobs and network rule tasks. A worker
that already holds a lease cannot process or reschedule fenced work. The lease
lookup checks the predicate under its existing transaction and row lock before
any processing. Heartbeat and timer work use their existing behavior. Source
admission already passes the machine guard. Temporal evaluation and finalization
run through the guarded worker and use their existing source binding.

Browser read sessions still use their existing shared tenant head lock, and
export preparation uses its writer lock. The retention producer must use the
tenant writer lock and verify locked source jobs and tasks are all terminal
before it commits a fence. The independent negative worker path can use a
compatible key-only tenant lock, so the future producer must also verify work
rows. The expiry guards add no lock upgrade.

## Evidence

The 7 pre-fix browser API cases returned an expired event, returned a cursor
counting expired rows, issued CSV, or returned positive evidence or a bundle.
Four pre-fix worker cases accepted or completed fenced work. Logs and XML use
the checkpoint119-red and checkpoint119-worker-red artifact prefixes.
The PostgreSQL fixtures inject expiry rows to exercise visibility before
physical deletion. They also test a conflicting evidence fence as an integrity
failure. No producer or delete action is involved.

The broader regression verifies the new behavior and the current and historical
consumers. The historical fixture models the pre-retention producer only
after verifying that the pre-retention schema lacks the retention tables.
It clears cached claim statements around the fixture so current tests cannot
reuse its test-only predicate.

The scoped PostgreSQL regression passes 315 cases in 1186.92
seconds with zero failures or skips. It covers all 11 new cases plus active
event, monitoring, export, positive and sensor evidence, bundle, queue, window,
sensor gap, source completion, historical migration and contract regressions.
The runtime and test file hashes match the validated inputs. Reports are in
artifacts/checkpoint119-native.*.

A separate PostgreSQL lock test passes in 3.48
seconds. PostgreSQL reports the reader blocked by the exact writer backend.
After the writer commits, the reader returns an empty event page for the
fenced source. Reports are in artifacts/checkpoint119-lock.*.

Ruff checks and formatting, including the final concurrency test, strict typing for 161 sources, offline
packaging and both contract checks pass. The main checkout passed all 13
readiness checks and its three containers were healthy. The prior main runtime
continues to serve the developer environment. Full browser, capacity and
release acceptance remain required.

The API behavior uses existing response schemas and authorization. OpenAPI and
the browser client check current without regeneration. The API wheel and source
archive build offline. Changed Python modules match the built wheel bytes.

## Next

Implement authorized run creation and audit in one transaction, lock and
recheck eligibility, then add bounded deletion and explicit retry. Follow with
full admin contracts, browser settings and end-to-end release review. The
developer environment still uses the accepted main schema. Retention remains
disabled. All later MG-066 entities and release and approval gates remain open.
