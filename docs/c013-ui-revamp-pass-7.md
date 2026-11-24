# c013 - UI revamp pass 7 (list pages, settings-style bento, scenario suites)

Workstream U. Spec: `docs/claude-plans/ui-revamp.md`, "Opus review of pass 6". Scope: `apps/web` (new `lists.css`, `stat-strip.tsx`), one test timeout. No API, migration, contract or dependency change.

## What shipped

- **Stat strip** (`stat-strip.tsx`, styles in `lists.css`) on Alerts, Incidents, Network events, Devices and Sensors. Four compact cards, the first in the hero gradient. Every number is counted from the page of records already loaded and labelled "this page"; there are no trends, no cross-page totals and no coverage claims. Cards render only once data exists. Labels are chosen so that no exact-text locator in `tests/app` collides ("Alerts loaded", "Medium-severity alerts", "Sensors with recent contact", ...). The reference's arrow chips are deliberately not drawn: a non-interactive arrow would imply navigation, and a real button would add accessible names that tests may collide with.
- **Filter toolbar.** The Filter card and the Saved filters card on Alerts, Incidents and Network events now sit in one `.filter-toolbar` card (the two existing sections are wrapped, not rewritten, so headings, labels, roles and the saved-filter flow are untouched). Selects, Apply and Clear share one row; the saved-filter heading, Refresh, retention and choice row are one flex-wrap block; the "Creation-time and reference filters" and "Save or manage a filter" disclosures stay as pills. The empty saved-filter `role=status` line is kept in the accessibility tree but taken out of layout (hiding it removed it for `getByRole("status")`, which broke three saved-filter tests; found and fixed). Devices already had a compact toolbar and only gained the strip.
- **Two-column bento.** Settings: workspace label, boundaries and every retention panel now flow in a two-column grid (`.bento-columns`, one column below 1100px; non-panel notices span the row). Users: accounts table beside a column with the permissions note and an "Accounts on this page" count card (loaded page only). Audit: a "Local audit chain" card (dark feature-gradient head with a status line, light controls below, so text stays AA-contrast) beside the filter card; the status line says "Not yet checked in this session" until a check was requested and then reflects the last result. No check semantics changed.
- **Test timeout.** `tests/app/retention.spec.ts` "administrator recovers the exact positive evidence expiry receipt" now has `test.setTimeout(60_000)`, like the other multi-step retention specs (see scenario results below). No assertion was changed.

## Screenshots

`artifacts/ui-revamp/pass-7/<page>-1440.png`, `-390.png`, `-1440-reduced.png` (ignored by git) plus `axe-report.txt`.

## Scenario suites

- `--volume-scenarios tests/app/volume-evidence.spec.ts`: root cause is not a UI regression. Four runs, each time a different set of tests failed (9, then 4, then 1 of 22), and every one passes on rerun. The failures were 30 s test timeouts inside `AxeBuilder.analyze()` and a 5 s sign-in wait for the Overview heading (machine under memory pressure and a dev server recompiling while other work ran), and one test race: `result.json()` on a response whose page had already navigated ("Response body is not available for a response that was navigated away from", spec line 353, mobile). That race is in the spec, not the app; left unchanged and reported.
- `--positive-expiry-scenarios tests/app/retention.spec.ts --project=desktop`: "recovers the exact positive evidence expiry receipt" failed at the 30 s default timeout waiting on the removal read ("Checking the evidence removal record...") and passes in 30.6 s with a longer timeout, so the budget was borderline; fixed with the 60 s timeout above. The other tests in that file that fail in this lab (`:138`, `:412`, `:576`) expect positive evidence disabled or the `metadata-v1-normal` source and belong to the plain and `--retention-scenarios` runs; the lab runs only the test that skips otherwise.
- `--configuration-retention-scenarios tests/app/inventory.spec.ts --project=desktop`: 8 passed.
- `tests/app/dns.spec.ts` (updated by F1b): 4 passed (desktop and mobile).

## Verification

- `pnpm format:check`, `pnpm --filter @mediguard/web lint` and `tsc --noEmit` clean.
- Axe plus `scrollWidth` against the live dev app (admin): 0 violations and no horizontal scroll on all 13 page views at 1440, 390 and 1440 reduced motion (39 checks). Screenshots in `artifacts/ui-revamp/pass-7/` (`axe-390.txt`, `axe-reduced.txt`; the 1440 results were printed by the run and were all `axe=0 sw=1440`).
- App suite, run in batches with `scripts.app_e2e` (desktop and mobile unless noted), nothing else running on port 3100 (orphaned `next dev` servers from killed runs were cleared; one listener that appeared mid-session belonged to another process and was waited out, not killed):
  - settings, users, audit: 62 results, all passed after rerunning two desktop settings tests that hit 30 s timeouts under load (both pass alone).
  - shell, saved-filter-retention, csv: 31 passed, 7 skipped by design.
  - analyst: 59 passed, 1 failed (mobile `:625`, the known 120-per-minute read-budget flake from c009); passes on rerun.
  - inventory, sensors, investigation-holds: 54 passed, 2 skipped.
  - baselines, identity, dialogs, landing, overview, session-visibility: 81 passed, 1 skipped, 2 mobile failures (baselines `:403`, session-visibility `:145` at a 30 s timeout) that pass on rerun.
  - saved-filters: desktop and mobile 11 passed each, after fixing a regression of mine (see above).
  - `--retention-scenarios` retention.spec: 24 passed, 2 skipped.
  - volume-evidence, positive-expiry, configuration-retention and dns: see "Scenario suites".
- Honest caveat: this machine is slow enough that several tests exceed their 30 s budget in a batch and pass alone. Every failure passed on an isolated rerun; there is no known failing test. A single uninterrupted `pnpm test:app` was not run for the same memory reason.
