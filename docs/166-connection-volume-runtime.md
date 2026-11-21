# Checkpoint 166 - Original-policy volume detection

[MG-098](22-issue-backlog.md) · [FR-014/018/019 and NFR-003/006/009/011](02-requirements-and-acceptance.md) · [ADR-0046](adr/ADR-0046-approved-connection-volume.md)

## Runtime

Schema 0032 registers NET-004 version 1 without changing the four existing rule definitions. Its frozen specification requires original high static identity, an active historical baseline and both recorded counters. Exact integer addition must exceed the original approved limit. Equality and zero do not trigger; a missing counter is unavailable evidence. The sum can exceed signed 64-bit range.

Dispatch creates the fourth event task only when the original referenced baseline revision has a non-null limit. It reads that configuration with the catalog query, rather than querying today's policy or adding a round trip. Retention uses the same correlated predicate to require the exact per-event task set. Legacy events retain three tasks and NET-003 finalization. An absent or damaged unused volume definition cannot block an unconfigured source.

Tasks retain the existing lease fence and exclusive tenant transaction. Positive matches group by the original device, responder tuple, rule version and five-minute bucket. They preserve human status, assignment, resolution and version while updating detector timing. Existing source pinning applies. Downgrade to schema 0031 is allowed before volume use and refuses any recorded volume task, evaluation or alert.

## Evidence and privacy

Alert and rule filters accept NET-004. Positive reads validate the reason, tuple, source, catalog, original baseline and the same arithmetic predicate. Administrator and analyst evidence adds exact decimal-text origin bytes, response bytes and approved limit. Viewer evidence keeps those counters out and returns null volume detail, preserving ADR-0028.

Retirement recovery uses the same positive validation. A bounded streaming digest binds the original volume counters, baseline and evaluation references, including a change that still exceeds the limit. Cases without NET-004 keep their previous detector digest. Existing portable version 7 remains unchanged.

Volume assistance explicitly fails closed until the separate fact and citation integration is reviewed. No counters have been added to external provider disclosure. The optional provider remains disabled in tests. Dashboard volume publication, evidence presentation and filter controls, assistance, ordinary forwarder acceptance and protected physical restore remain required before MG-098 completion.

## Synthetic scenario

The reviewed, packaged `metadata-v1-volume` fixture has seven fictional records: zero, 499, 500, 501, a missing counter, two maximum signed 64-bit counters and an unknown origin. With the original approved limit of 500 and the normal static mapping, six volume tasks produce two matches in one alert. The unknown origin has no configured volume task. The packaged copies and manifest are checked by the fixture catalog.

## Verification

The new normal-path regression first showed successful ingestion with no NET-004 evaluations. The first implementation run exposed missing database reason/decision constraints; these were added without weakening the checks. The broader regression then exposed two historical tests using today's baseline producer against schema 0011. Their scoped historical fixture now maps only the original columns and disposes that mapping afterward. Both targeted historical cases passed in 11.66 seconds.

All 820 API unit tests passed in 108.65 seconds, including deterministic volume boundaries and the assistance guard. All 351 client tests passed. All 18 fixture catalog tests passed in 0.70 seconds.

Both connected viewer evidence journeys passed on desktop and mobile in 53.2 seconds, using the regenerated browser contracts. The production build caught a missing volume-reason label; after adding it, the pinned Node 24.22.2 and pnpm 10.33.4 build passed. Web lint passed. Ruff checked the complete repository, all 596 Python files were formatted and strict mypy passed on 177 sources. Official generators produced matching 105-operation OpenAPI and 96-operation browser contracts.

The API and contracts wheels and source archives built with the pinned offline backend. Both volume fixture files inside the built contracts wheel exactly matched the reviewed originals. The complete-path local secret scan found zero findings across 35 paths, with all 13 added Markdown links resolving. A separate scan of the final reason label and historical-fixture changes also found zero findings. The staged whitespace check passed.

The affected PostgreSQL regression passed all 222 cases in 920.80 seconds across volume runtime, existing deterministic workers, temporal windows, original investigation reads, retirement recovery, source eligibility and baseline constraints. A final refinement added equal-total directional corruption; all four retired-volume recovery cases then passed in 24.61 seconds. The current volume module has 18 cases.

Actual commands included `pytest -q --require-postgres --tb=short` against `test_connection_volume.py`, `test_detection_worker.py`, `test_failure_windows.py`, `test_investigation_reads.py`, `test_investigation_recovery.py`, `test_retention_eligibility.py` and `test_baseline_constraints.py`; a separate `-k retired_volume` run; `pytest -q apps/api/tests`; `pnpm test:client`; `python -m scripts.app_e2e --grep "viewer reviews actual overview"`; `pnpm --filter @mediguard/web build`; `pnpm lint`; Ruff and strict mypy over all first-party sources; and offline uv builds for the API and contracts packages. Commands used the pinned tools and the allowlisted test environment; PostgreSQL used owned random schemas in the loopback `mediguard_test` database. No shared services or external providers were changed.

No new dependency was added. This checkpoint did not rerun the Linux capacity, native Zeek or live-capture qualification gates. Full volume UI, assistance, forwarder, physical restore and shared promotion remain explicitly open.

## Next

Complete the MG-098 baseline dashboard, original volume presentation, supported assistance, forwarder and physical recovery acceptance. Rehearse schema 0030 to 0032 on an owned restore before proposing any shared promotion. MG-066 later lifecycles, MG-067/103 managed recovery and broader release gates remain open. The shared developer demo remains the separately authorized schema 0030 implementation.
