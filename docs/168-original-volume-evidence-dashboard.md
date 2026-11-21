# Checkpoint 168 - Original connection-volume evidence in the dashboard

[MG-098](22-issue-backlog.md) · [FR-014/018/019 and NFR-003/004/006](02-requirements-and-acceptance.md) · [ADR-0046](adr/ADR-0046-approved-connection-volume.md)

## Investigator workflow

NET-004 is selectable in both alert and incident rule filters. Administrator and analyst evidence shows the original origin bytes, response bytes, exact total and approved limit for each positive match. BigInt arithmetic preserves the total `18446744073709551614` from two maximum signed 64-bit counters. The existing source clocks, identity confidence, historical revision references, severity and evidence confidence remain distinct.

Only the original evidence DTO supplies the approved limit. A later administrator approval of 1000000 bytes leaves the original 500-byte match evidence unchanged. Viewers retain the bounded provenance and investigative reason; counter values remain restricted, including if an altered response unexpectedly supplies them.

The UI checks canonical counter text, individual range, a positive limit and the strict comparison before showing arithmetic facts. An inconsistent match shows unavailable volume evidence and an explicit refresh. Malformed wire data is rejected before facts render, through the existing safe error and retry control. No refresh happens automatically because a comparison is inconsistent.

The light reference prototype adds an illustrative volume signal, exact facts and the same viewer display boundary. It remains a clearly labelled local preview with no authorization or detector effect. Existing Hugeicons and layout tokens are preserved. The NET-003 and SYS-001 preview severity/confidence badges now agree with their frozen rule catalog; the overview and navigation include all five illustrative signals.

## Reviewed lab scenario

The existing disposable application harness accepts `--volume-scenarios`. It admits the original failure and peer fixtures under their captured policies, then publishes the fictional volume limit and admits the packaged `metadata-v1-volume` input through the ordinary machine API. It uses exact raw record strings, preserving counters above JavaScript's safe integer range.

The opt-in lab has 18 admitted events, 18 duplicates, three source completions and exactly two NET-004 matches in one alert. Only six original configured volume observations receive the extra task. The unknown origin receives no NET-004 task. The default lab retains its 11 events, 11 duplicates, two completions and eight total network/sensor alerts. External AI remains disabled.

Run from the configured disposable development checkout:

```powershell
.venv/Scripts/python.exe -m scripts.app_e2e --volume-scenarios volume-evidence.spec.ts
.venv/Scripts/python.exe -m pytest -q --require-postgres tests/integration/test_app_scenarios.py
```

The browser checks provision scoped test users, read the actual API, change a later approval, and exercise both viewports. They also alter selected wire responses to prove that missing counters, equality, a zero limit, an excessive individual counter and malformed text cannot become trustworthy displayed arithmetic. Explicit retry restores the real original evidence. The viewer test proves unexpected counter fields stay out of the rendered view.

## Verification

All 18 volume browser cases passed in 1.2 minutes, including role boundaries, actual filtered rows, exact arithmetic, original policy after a later approval, explicit read recovery, accessibility and viewport fit. All 354 client tests passed. Ruff checked all Python sources, 597 files were formatted and strict mypy passed on 177 first-party sources.

The four fixed/advancing-clock PostgreSQL scenario cases passed in 64.73 seconds, including exact per-event task sets. The default viewer browser journeys passed twice, once per viewport, in 26.3 seconds. The production build, web lint and formatting gate passed. All eight final prototype cases passed in 22.1 seconds with two browser workers. Screenshot inspection confirms the exact large total and original limit fit the desktop and mobile evidence layout.

The initial prototype attempts exposed title selectors that omitted accessible context and a combined baseline/navigation test exceeding its unchanged 30-second budget under host contention. Corrected selectors and separate baseline and navigation cases preserve every assertion; the final bounded run passed without retries or a timeout increase.

Commands also included `pnpm test:client`, `pnpm lint`, `pnpm build`, `pnpm format:check`, Ruff check/format and strict mypy. The prototype command used the owned static-server config at `artifacts/checkpoint168-prototype.config.ts` with `--workers=2 --max-failures=1`; it does not reuse the unrelated service on port 3000. The staged scan checked all 16 changed paths, found zero secrets and verified 17 added local Markdown links. No dependency, database schema, shared deployment or provider configuration changed. The full PostgreSQL suite and dependency audit were not repeated for this UI/lab increment; checkpoint166 remains the last broad runtime gate.

## Next

Complete MG-098 assistance facts/citations and ordinary forwarder acceptance, then physical recovery and a combined additive upgrade rehearsal. Shared promotion remains separate. Continue MG-066 later lifecycles, MG-067/103 managed recovery and the broader release gates. The shared demo remains schema 0030.
