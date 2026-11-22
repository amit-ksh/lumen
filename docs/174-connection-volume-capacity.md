# Checkpoint 174 - Repeated connection-volume capacity

[MG-098/099](22-issue-backlog.md) · [NFR-008](02-requirements-and-acceptance.md) · [ADR-0046](adr/ADR-0046-approved-connection-volume.md) · [Existing measured profile](65-synthetic-pipeline-capacity.md)

## Passing local capacity profile

The pinned Linux image `sha256:12bb6dcce61a1f011a78f583e42761a1f8b27ce109713aa660495b9687b9c108` passed all 25 cases in 241.69 seconds. They cover the four measured profiles, 19 fixture catalogue cases and two real spool-full cases. The guarded runner exited zero after verifying all four measurements and removing its owned container. Every measured repetition passed its exact correctness, replay, finalization and audit checks.

| Profile and repetition | Full pipeline records/s | Maximum conservative latency | Admission records/s |
| --- | ---: | ---: | ---: |
| Legacy 1 | 25.145756 | 3.438375 s | 89.562220 |
| Volume 1 | 21.168957 | 3.621807 s | 91.627711 |
| Legacy 2 | 24.268941 | 3.291123 s | 88.546314 |
| Volume 2 | 20.622304 | 4.545953 s | 98.202267 |

Each repetition clears the existing 20 records/s and five-second limits on the finite four-worker, reviewed-fixture Linux ASGI and PostgreSQL 18.7 profile. Wider host-resource, native capture, saturation and production acceptance remain open. The final affected PostgreSQL, TCP and CLI suite passed all 183 cases in 1,377.76 seconds. The shared cutover still requires protected promotion.

A network-disabled image inspection verified exact bytes for 24 changed runtime, test and fixture paths. The initial comparison included a fixture README excluded by the build context. The four offline API and contracts distributions contain 11 exact changed source or fixture entries in each archive format and contain zero environment-file variants or private build paths. The first nested browser-contract command warned about the host's Node 22.16.0 PATH. An explicit Node 24.22.2 run verified OpenAPI and all 96 browser operations. The final staged scan found zero secrets in 34 paths and resolved 14 added local links.

The 183-case run covered `test_ingestion.py`, `test_source_completion.py`, `test_failure_windows.py`, `test_detection_worker.py`, `test_connection_volume.py` and `test_forwarder_tcp.py` under `pytest --require-postgres` against the isolated test database. It includes the six ordinary TCP fixtures, both combined quarantine and human-gap journeys, and all three CLI crash, acknowledgement-loss and rotation cases. Lint, formatting and strict typing also passed on the exact source.

Next under MG-098, qualify the passing runtime for the protected schema 0032 developer cutover using the [upgrade rehearsal](172-volume-upgrade-rehearsal.md) and [cutover procedure](173-approved-demo-service-recovery.md). Continue MG-099 broader resource qualification, MG-081 passive identity and MG-066/067/103 evidence lifecycle and managed recovery independently. The local benchmark leaves the wider release gates open.

## Plan

Preserve the original three-rule 1,000-record workload and its two measured runs. Add a separate reviewed and identically packaged 1,000-record synthetic metadata workload with the same source times, fictional addresses, topology, peer/port positives, four independent worker processes and bounded admission pattern. At an original approved limit of 500, include 100 equal totals, 100 just above, 100 exact double-int64 maximum totals, 100 missing counters and 600 recorded zeros.

Expect 4,000 evaluations, 400 exact positive rule/key memberships, three alerts and three incidents, with no NET-003 positive. Preserve idempotent reverse fresh-UID replay, receipt-bound finalization, exact original policy/counters and audit verification. Repeat both legacy and configured-volume profiles twice in the existing pinned, guarded Linux image. Retain every existing throughput, latency, bounded wait and worker-count assertion. Do not run this hardware characterization concurrently with browser acceptance or other heavy tests.

The initial fixture and capacity work led to verified bottleneck fixes in ingestion, inventory and baseline reads, detection scheduling and the temporal writer path, and idle retention statements. This is an isolated code and evidence change with no migration or dependency update.

## Earlier measurements and diagnostics

The new catalogue check first failed because the reviewed input did not exist. After adding the separate source/package bytes, all nineteen catalogue cases passed; original workload bytes were unchanged.

The first complete guarded image run finished with four measured failures and twenty-one other passes in 311.59 seconds. Every measured case passed exact correctness, replay, finalization and audit checks before missing its throughput target. The volume cases also exceeded the latency target:

| Profile/run | Complete pipeline records/s | Maximum conservative latency |
| --- | ---: | ---: |
| Legacy 1 | 19.503 | 4.906 s |
| Volume 1 | 15.131 | 6.297 s |
| Legacy 2 | 18.448 | 3.991 s |
| Volume 2 | 14.996 | 6.664 s |

Retain the actual first report, log and image identities under ignored checkpoint174-first artifacts. No target or correctness assertion is waived.

The continuous worker slept after every completed tenant traversal, including productive work. A focused paging/cancellation regression reproduced the delay: waits were seven seconds after both productive and idle traversals. The minimal correction yields through the existing sleeper with zero delay after progress and retains the configured pause after no progress, including leased-only work. Queue rotation, bounded batches, cancellation callbacks and infrastructure backoff remain unchanged. All fourteen worker CLI cases pass; strict typing passes all 177 sources and the API contract is current.

The corrected full guarded capacity run is still required. No final throughput or latency acceptance is claimed yet.


## Profiling and idle-queue follow-up

The scheduling-only repeat also reports four performance failures and twenty-one other passes in 314.98 seconds. Legacy rates were 17.964/19.171 and configured volume 15.243/15.292 records/s, with volume maxima 5.487/5.894 seconds. These second reports, logs and image metadata remain separate.

A standard-library profiler mounted only a public instrumented test copy into the existing unprivileged read-only image. That diagnostic run retained every performance assertion and failed as recorded; its timings include profiler overhead and are not acceptance. Across the four workers, the profile shows substantial time in database calls and repeated idle retention/queue checks. The integration fixture includes an inactive second tenant; it still receives each fair round of checks.

The candidate now reads eligibility for all four detection queues in one fresh statement and attempts only currently eligible queues. Both this read and the original UPDATE use the same cached SQL structure and current tenant/time bindings. No database rows, authority or timing decision is cached. The original SKIP LOCKED update, opaque token, expiry, attempt limits, source fences, queue rotation, separate claim commit and canonical consequence remain authoritative. A stale presence result cannot grant a lease. The existing empty-tenant test first failed with ReadOnlySqlTransaction and now passes inside a read-only transaction. Atomic active claim and committed lease visibility cases also pass.

Cleanup installs the same 3-second statement, 1-second lock and 10-second transaction deadlines through one pg_catalog.set_config statement. Both real PostgreSQL commit and rollback checks confirm the values and their reset after transaction end. This uses the transaction-local form described by the [PostgreSQL documentation](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-SET).

All 114 affected PostgreSQL regression cases passed in 343.76 seconds. Full Python lint and formatting passed across 347 files. The API and contracts each produced a wheel and source distribution. Six changed source and fixture entries matched the wheels byte for byte and the wheels contained no private paths.

The uninstrumented repeat with the queue prefilter and cleanup change passed both legacy capacity runs. It finished in 280.92 seconds with 23 passes and two volume throughput failures. The four runs again passed correctness, replay, finalization and audit checks.

| Profile/run | Complete pipeline records/s | Maximum conservative latency |
| --- | ---: | ---: |
| Legacy 1 | 21.651 | 3.756 s |
| Volume 1 | 17.057 | 4.727 s |
| Legacy 2 | 22.334 | 3.742 s |
| Volume 2 | 16.606 | 4.771 s |

## Independent volume evaluations

Three isolated PostgreSQL reproductions showed that two non-matching NET-004 evaluations could not both reach evaluation under the prior writer lock. Each failed at the two-worker barrier in the zero, equality or missing counter case.

Extend the scalar lock hint to read the tenant's original baseline limit and the event's two recorded counters. Use exact Python integer addition in the hint and preserve fresh canonical policy validation within completion. Non-matching work can take the existing key-only head lock. Missing policy identifiers or limits and possible matches keep the writer lock. A deliberately wrong hint for the sum of two maximum signed 64-bit counters must fail before storing an evaluation, positive match or audit entry. The original committed lease remains usable with the correct lock.

All four focused PostgreSQL cases passed in 12.05 seconds. The broader PostgreSQL group finished in 1,061.52 seconds with 153 passes and two historical migration failures. The older test fixture already cleared the outer claim cache but missed the new lower-level candidate cache. After a current-schema claim warmed it, the old-schema simulation reused SQL referencing retention_runs, which its schema intentionally lacks.

The historical fixture now clears the candidate, claim and availability templates before and after simulating the pre-retention producer. Current-schema worker guards remain in use. The ordered current-schema claim, both historical cases and all current retention source guards passed together: 38 cases in 136.21 seconds. The uninstrumented lock-change repeat preserved correctness, replay, finalization and audit on all four workloads. It reported two throughput failures and 23 passes in 271.88 seconds. The legacy profile passed both gates on both runs. Both configured volume runs met the five-second bound and missed the throughput target.

| Profile/run | Complete pipeline records/s | Maximum conservative latency |
| --- | ---: | ---: |
| Legacy 1 | 22.437 | 4.022 s |
| Volume 1 | 18.850 | 3.850 s |
| Legacy 2 | 21.337 | 4.282 s |
| Volume 2 | 18.376 | 4.947 s |

## Combined query experiment

One candidate read the rule definition, existing result and original event together under the current lease. All 95 affected PostgreSQL worker, volume and window cases passed in 334.50 seconds, and 81 scoped unit cases passed. The full uninstrumented gate reported two configured throughput failures and 23 passes in 282.04 seconds. Both latency profiles passed. The lower rates did not justify the change, so the worker again uses its separate authoritative reads. Keep the exact experiment image, report and log under ignored checkpoint174-combined-query artifacts.

| Profile/run | Complete pipeline records/s | Maximum conservative latency |
| --- | ---: | ---: |
| Legacy 1 | 20.565 | 4.147 s |
| Volume 1 | 17.228 | 4.494 s |
| Legacy 2 | 20.269 | 3.538 s |
| Volume 2 | 18.529 | 4.224 s |

## Bounded polling for idle tenants

The two-tenant regression reproduced idle rechecks 0.25 seconds apart while the other tenant continued processing. A tenant now waits up to one second before repeating an idle scan inside the same busy batch. Apply this only after both detection and cleanup report idle. The next batch starts a fresh scan. The monotonic scheduling clock is separate from the injected source and server clocks. Work budgets, queue rotation, pagination, lease state and recovery remain in their existing paths.

The two-tenant regression and the existing bounded pagination and queue rotation cases passed together in 9.71 seconds. The previously idle tenant processes a timer that becomes due while the other tenant processes network work in the same batch. The 44 affected PostgreSQL sensor, retention and rate-bucket cases passed in 105.41 seconds. All 81 scoped unit cases and strict typing across 177 source files passed. The four API/contracts distributions built again, with all six changed wheel entries matching source bytes and zero private paths. The scheduler image's full uninstrumented profile finished with four throughput failures and 21 other passes in 321.47 seconds. All correctness, replay, finalization and audit checks passed. Ingestion was slower than in earlier runs, and a host sample showed under 700 MiB of available memory with substantial CPU use outside the test containers. This sample does not identify a cause for the slowdown.

| Profile/run | Complete pipeline records/s | Maximum conservative latency |
| --- | ---: | ---: |
| Legacy 1 | 18.038 | 4.337 s |
| Volume 1 | 15.495 | 5.137 s |
| Legacy 2 | 19.077 | 4.095 s |
| Volume 2 | 16.181 | 5.407 s |

A back-to-back diagnostic used the same guarded volume test and existing assertions. The earlier image measured 14.387 records/s and 5.290 seconds maximum. The scheduler image measured 17.190 records/s and 4.437 seconds maximum. Ingestion rates were 38.065 and 37.856 respectively. Both attempts passed exact correctness and missed throughput. Retain both results. Keep the scheduler candidate while profiling the configured volume path. The full capacity requirement remains open.


## Reduce work inside ingestion's tenant lock

The configured volume profile again passed correctness before its measured failure. With profiler overhead it measured 13.746 records/s and 5.775 seconds maximum. This is diagnostic evidence only. In one worker the tenant-head lock accounted for 20.50 of 48.03 cumulative seconds in completion. Audited source admission and positive/temporal work retain their existing writer locks.

The ordinary six-record HTTP test first observed six locked source-clock reads. Ingestion now passes the same locked row through accepted records in one transaction. It validates tenant and source again before use and preserves admission order, exact intermediate watermarks and closed-clock refusal. The six-record test now observes one lock, exact watermark history and the same finalization, match and witness rows. The seven focused temporal, historical and replay cases passed in 41.37 seconds.

A one-record HTTP request against the seven-record volume fixture initially computed eight digests. The verifier now hashes only matching requested keys, after checking the same manifest and content pins. It stores no new cache. The measured request now computes two digests, preserves its indexed acceptance and the full case still verifies original volume, later matches, unchanged human resolution and retention pins. That regression passed in 4.60 seconds. All 347 Python files pass lint and format, strict typing covers 177 sources and the OpenAPI contract remains current.

All 133 affected PostgreSQL ingestion, completion, window and volume cases passed in 423.86 seconds. Four fresh API and contracts distributions built with eight changed wheel entries matching source bytes and zero private paths. The 26-path staged scan found zero secrets and verified nine local links. The exact guarded uninstrumented profile finished in 252.26 seconds with 24 passes and one throughput failure. Both legacy runs and the first configured run passed both thresholds. The second configured run measured 19.9930199517 records/s. It remains a failure under the exact 20 records/s gate. Every repetition passed its correctness, replay, finalization and audit assertions.

| Profile/run | Complete pipeline records/s | Maximum conservative latency |
| --- | ---: | ---: |
| Legacy 1 | 24.303 | 3.234 s |
| Volume 1 | 20.822 | 3.697 s |
| Legacy 2 | 23.465 | 3.619 s |
| Volume 2 | 19.993 | 4.025 s |

## One scoped lookup for existing batch keys

The mixed receipt regression observed three record-key reads before the change. The guarded ingestion transaction now reads only the existing IDs and digests for the request's valid keys in one tenant, sensor and source-scoped statement. It incorporates each successful new record into that transaction's lookup, in request order. This preserves conflicts and duplicates within the same batch as well as across requests. No database decision is carried across batches.

The first mixed batch now uses one read and returns one acceptance, one duplicate with the same event ID, one malformed-row rejection and one same-key conflict. The four focused receipt, conflict, concurrent ingestion and largest-batch cases passed in 10.13 seconds. All 98 affected PostgreSQL ingestion, completion and volume tests passed in 269.90 seconds. Strict typing covered 177 sources. The staged scan found zero secrets across 27 paths and verified nine added local links. The exact guarded capacity profile is running with the same workload and assertions.


The next four-run gate finished with 23 passes and two configured throughput failures in 267.61 seconds. The configured repetitions measured 18.191 and 18.379 records/s with maximum latency of 4.648 and 3.841 seconds. Both legacy repetitions passed at 21.107 and 22.360 records/s. All repetitions passed their exact correctness, replay, finalization and audit checks. Preserve this report under the batch-key artifact names.

## Reuse the mapping parent IDs

The real API's ambiguous-identity test observed two mapping reads. The resolver already loaded every selected revision and its parent. Carry each pair directly to ingestion and preserve its bounded ordered candidates. The verified case now records both exact parent bindings in one read and leaves the device unresolved. That case passed in 2.82 seconds. Full Python lint, formatting and strict typing passed, and the API contract remains current. The wider PostgreSQL identity, snapshot, volume and forwarder group finished with 86 passes and five unrelated ordinary forwarder scenarios deselected in 866.48 seconds. The run includes ordinary volume forwarding, both combined TCP cases and all three CLI crash and replay cases. Four API and contracts distributions built, with nine current source and fixture entries matched in their wheels. The staged 29-path scan found zero secrets and nine new links resolved. The pinned image `sha256:799da170ce3ff1e5f95b1d0f86682404bea973b1c5828707fa0cfade0998ca15` finished with 23 passes and two configured-capacity failures in 264.66 seconds. Every repetition passed exact correctness, replay, finalization and audit. The second configured repetition also missed the latency bound. The mapping-reuse image metadata, report and log remain separate in ignored artifacts.

| Profile/run | Complete pipeline records/s | Maximum conservative latency |
| --- | ---: | ---: |
| Legacy 1 | 22.745 | 3.857 s |
| Volume 1 | 19.324 | 3.925 s |
| Legacy 2 | 23.357 | 3.011 s |
| Volume 2 | 17.310 | 5.486 s |

## Read the original baseline context together

A PostgreSQL HTTP regression reproduced three context reads for active, expired and retired policy, two for a future publication and one for missing configuration. Read the scoped baseline, its highest eligible revision and archive time in one statement. Keep the original revision ordering before state and end-time checks, existing archive precedence and separate bounded policy member reads with fail-closed count validation. The HTTP cases now observe a single context read and retain all five exact stored reasons and revision bindings. Eleven focused PostgreSQL cases passed in 26.77 seconds, including the historical boundary, archive, incomplete snapshot, tenant and exact volume-limit cases. Lint, format checks for 347 files and strict types for 177 sources pass. The full guarded Linux image `sha256:76e6a211b09eb5a2397b3efb639cb04a92b9a8ac7be5353bf10e3855b22075d8` finished with 22 passes and three throughput failures in 279.22 seconds. All four repetitions passed latency, exact correctness, replay, finalization and audit. The first pair also showed lower ingestion throughput than the second pair. These measurements do not isolate an end-to-end performance gain from the baseline query change. Keep this report separate from the mapping-reuse run.

| Profile/run | Complete pipeline records/s | Maximum conservative latency |
| --- | ---: | ---: |
| Legacy 1 | 18.831 | 4.486 s |
| Volume 1 | 16.993 | 4.452 s |
| Legacy 2 | 22.907 | 3.662 s |
| Volume 2 | 18.598 | 4.012 s |

The broader historical policy and connection-volume PostgreSQL suite passed all 31 cases in 117.05 seconds. The offline API wheel and source archive both match the revised baseline implementation bytes. The staged scan of 30 paths found zero secrets and resolved nine added Markdown links. Keep the capacity checkpoint open. Profile the original NET-003 event path under the tenant writer lock and verify any narrower query against historical, late-event and finalization cases before repeating the unchanged 20 records/s gate.

## Fenced NET-003 reads and ordered batch inserts

A diagnostic overlay on the prior pinned image measured all 1,000 NET-003 event tasks. The four workers accumulated 21.107 seconds in the tenant lock call and 8.769 seconds in the evaluator under that lock. These are sums across workers. The instrumented repetition passed exact correctness, replay, completion and audit at 17.234 records/s with 4.327 seconds maximum latency. It missed the throughput gate and is kept as diagnostic evidence.

The first focused test run used an incomplete fixture identifier. After correcting it, the actual fenced worker reproduced three reads for the event, original admission and prior evaluation. A tenant and source-scoped statement now returns that context once per task after the existing lease check. Missing-event and missing-admission errors remain distinct. The new test confirms that the ordinary successful connection binds to the original event, writes `not_failure` and creates no failure-window anchor. All eight focused PostgreSQL cases also cover late promotion, immutable positive evidence and failure atomicity.

The six-record HTTP regression separately reproduced six inserts each for events, identity candidates, window admissions, outbox jobs and indexed receipt rows. Prepare the bounded rows in order, flush their event parents together, advance the locked source clock in accepted order and then write the dependent rows in the same transaction. Each table now uses one insert in that case. The test retains the exact prior watermarks, counts, finalization and immutable witness assertions. Nine focused PostgreSQL cases passed in 28.05 seconds, including conflicting identities, response loss, audit/commit rollback, historical backfill and the largest supported batch. Lint, formatting for 347 files and strict typing for 177 sources pass. The passing guarded capacity run used image `sha256:12bb6dcce61a1f011a78f583e42761a1f8b27ce109713aa660495b9687b9c108`.
