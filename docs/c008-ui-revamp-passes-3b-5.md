# c008 - UI revamp passes 3b, 4 and 5 (review fixes, landing, live signals)

Workstream U. Spec: `docs/claude-plans/ui-revamp.md` (including "Opus review of pass 3" and the orchestrator decisions). Visual reference: `references/dashboard-v2/reference-dashboard.webp`. Scope: `apps/web` plus tests and docs. No API, migration, contract or dependency change.

## What shipped

| Pass | Commit | Content |
|---|---|---|
| 3b | `81c2803` | Bento re-map (row 2: identity chart 6, visibility gaps 3, open investigations 3; row 3: recent alerts 5, contact gauge 4, heartbeat 3). Cards share row height and are flex columns, so the chart, gauge and buttons fill them. Chart: full-height columns, zero or empty columns are striped pills, a value chip with a dot sits above each bar. Gauge: solid green is only the recent share; stale is amber-hatched, unknown grey-hatched, a faint track shows the scale; legend swatches match. Visibility gaps is a reminder-style card with a headline count and a filled "Review visibility gaps" button. Alerts list is at most 4 rows (limit 4) with an arrow button per row named "Review alert: {title}". Shell: sticky full-height sidebar with the promo card pinned to the bottom, the top bar in its own rounded container, the main area its own rounded panel, all inside the white frame. `Time` shows UTC to the second and keeps the exact value in `dateTime` and `title`. Route changes focus `main` with `preventScroll` and scroll to the top (focusing `main` used to scroll the top bar out of view). |
| 4 | `23471f4` | Public landing at `/`: framed header with `nav` "Landing sections" and a "Go to sign in" link, hero with word-staggered h1 and the unchanged sign-in card (`Workspace access`, heading "Sign in to your workspace", labels, one "Sign in" button), a synthetic preview figure (inert, `aria-hidden`, fixed fictional values, caption "Illustrative synthetic preview. Not live data, not your workspace.", a "Pause preview" `aria-pressed` button outside the inert region, starts paused under reduced motion, runs only while in view and the tab is visible, new row every 6s), How it works (4 cards), Boundaries and limitations (7 cards), synthetic-demo band, footer. The static sections are a server component passed to the client gate as `landing`. New `tests/app/landing.spec.ts`. |
| 5 | see Log | 60-second refresh of the summary, alerts and open-investigations reads (`refetchInterval`, `refetchIntervalInBackground: false`), a visible "Pause live refresh" / "Resume live refresh" toggle with a note, heartbeat ring (3 x 1600ms, removed after 4.9s, only when a newer `latest_received_at` arrives), new-alert row highlight (1200ms once) plus a persistent "New since refresh" chip, count-up from the old value to the new one when a count changes, one polite live region combining what changed, skeleton lines in the two list cards while they load. |

## Truthfulness and boundaries

- Every number on the Overview still comes from the summary, alerts and incidents reads. The landing preview uses fixed fictional values and says so on the figure.
- Striped means "none retained / unknown" and never safe. The chart footer says striped columns are not a measure of safety. The gauge never draws solid green for stale or unknown contact.
- The heartbeat and new-alert signals only report that data changed. They make no claim about compromise or device state. The gap note "Silence is a telemetry gap, not a safe state." stays.
- No remediation, control, clinical or compliance wording was added. The landing states: no agent, metadata only, signals not verdicts, silence is a gap, no device control, no clinical use, AI drafts optional and off by default.

## Deviations (small, deliberate)

- The investigations list and the heartbeat card are stacked in the right-hand column (rows 2 and 3) as in the reference, instead of one card spanning both rows.
- The count-up on later changes runs on any `<1000` value change, not only the first load.
- The landing preview sits between the hero and "How it works" and keeps the spec's "Pause preview" control.
- The old `.sign-in-layout`, `.welcome-*` and `.network-figure` rules in `globals.css` are now unused and were left in place.
- The refresh covers three reads (summary, alerts, investigations) at 60s because the new-alert cue needs the alerts read. The API's rate limits apply to auth routes, so 3 reads per minute per tab is within budget.

## Verification actually run (worktree `claude/program`)

- `pnpm format:check` clean; `pnpm --filter @mediguard/web lint` clean (two `set-state-in-effect` errors in new code were fixed, not suppressed); `typecheck` clean; `pnpm build` passes; `pnpm test:client` 369 pass, 0 fail.
- `tests/app` via `python -m scripts.app_e2e` (desktop 1440x1050 and iPhone 13): `analyst.spec.ts` 60/60 (run alone); `shell`, `overview`, `session-visibility`, `users` and `landing` together 61/61. `overview.spec.ts` gained three tests (changed refetch pulse and new-alert chip using `page.clock`, the reduced-motion variant, pause/resume stopping the reads); no existing assertion was changed. `landing.spec.ts` covers the sign-in card, honest-boundaries content, inert preview with no form fields, axe, 320px and 640px reflow, and the pause control under reduced motion.
- Axe against the live dev app: 0 violations on the landing (1440, 390, 1440 reduced) and on the Overview (admin, 1440 and 390). `scrollWidth` equals the viewport at 1440 and 390.
- Screenshots (ignored): `artifacts/ui-revamp/pass-3b`, `pass-4`, `pass-5` (`overview-*` and `landing-*` at 1440, 390 and 1440-reduced, plus `-vp` viewport shots).
- `pnpm test:ui` was not run (its stock config uses port 3000, owned by the Codex checkout).

## Open

- Pass 6 (page adoption for Devices, Sensors, Segments, Alerts, Incidents, Baselines, Events, Users, Audit, Settings) is not started.
- Hidden-tab pausing relies on React Query's `refetchIntervalInBackground: false`; it is not covered by a spec (headless Chromium does not simulate a hidden tab reliably).
- `scripts/app_e2e.py` and the specs hard-code port 3100 (not configurable); runs here waited for it to be free.
