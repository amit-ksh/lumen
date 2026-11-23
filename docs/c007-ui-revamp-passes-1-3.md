# c007 - UI revamp passes 1-3 (tokens, app shell, Overview bento)

Workstream U. Spec: `docs/claude-plans/ui-revamp.md`. Visual reference: `references/dashboard-v2/reference-dashboard.webp`. Scope: `apps/web` plus tests and docs. No API, migration or generated-client change. No new dependency (CSS, inline SVG, small React hooks only).

## What shipped

| Pass | Commit | Content |
|---|---|---|
| 1 | `8081b77` | Primitive and semantic tokens in `globals.css`, legacy variables kept as aliases. Pill buttons, circular icon buttons, card panels with shadow rings (over a transparent 1px border), 24px pills, input border at 3:1 (`#7a8a82`), press scale 0.96 (with `.static` opt-out), hover only inside `@media (hover: hover)`, no `transition: all`, antialiasing on `body`, `text-wrap` balance/pretty, tabular numbers. `Icon` takes `strokeWidth` (1.5 or 2) and always uses `absoluteStrokeWidth`. |
| 2 | `855f0a1` | White frame, rounded sidebar and body panels, MENU / GENERAL groups (aria-hidden overlines), new icons, 4x24 green active bar, dark feature card in the sidebar, "Go to page" search pill with a native `<dialog>` (filters only the role's nav destinations, Ctrl/Cmd+K, Escape returns focus), monogram from `display_name` (no photo), mobile pill strip that keeps nav visible, 150ms opacity page fade. |
| 3 | see log in `docs/claude-program.md` | Overview bento (12 / 6 / 1 columns through a container query on `.bento-host`): hero stat "Retained alerts", Human investigations, Registered devices, Sensor contact; recent alert signals list; visibility gaps; sensor heartbeat dark card with a "Pause live time" toggle (`aria-pressed`); retained-event identity pill bars with a visually hidden table; contact-status semicircle gauge; open investigations; metadata scope. Skeletons, count-up overlay, staggered entrance, bar grow, gauge sweep, icon swap. |

## Truthfulness decisions

- Every number is from the existing summary, `alerts` (limit 5) and `incidents` (status open, limit 4) reads. No trend arrows, deltas, avatars, people or projects.
- A zero is never styled as safe: "No retained alerts. Not evidence of complete visibility." and "No sensors registered: no visibility." The stripe pattern means not observed or unknown.
- Silence is stated as a telemetry gap on the heartbeat card. "Heartbeat confirms receipt, not capture coverage."
- Severity, evidence confidence and identity confidence are three separate chips on each alert row. Human status chips (Open, Under review) are not safety claims.
- No remediation or device-control wording.

## Deviations from the spec (small, deliberate)

- "Review sensor visibility" is the arrow-chip name on the Sensor contact stat (today's link text). The visibility-gaps pill is named "Review visibility gaps" to avoid two buttons with the same accessible name.
- The alerts card header pill is visibly "See all" (aria-label "See all alerts") because "All alerts" is the single filled action in the page heading. Label-in-name holds.
- The gauge card is titled "Contact status" so it does not duplicate the "Sensor contact" stat heading.
- The mobile stat grid is one column below a 360px container (the 390 viewport has a 358px content box); two columns appear at or above 360px.
- The "unassigned" count in the human-investigations stat is omitted because the summary has no such field.
- The 60s Overview refresh, heartbeat pulse and new-alert attention are pass 5 and are not implemented here.
- The old `.overview-*` rules in `investigations.css` were removed (replaced by `overview.css`). Overview now shows stale data during a refetch instead of unmounting, so the entrance and count-up never replay on Refresh.

## Test changes

- New `tests/app/shell.spec.ts`: nav names and order, `aria-current`, role scoping, skip link focus, Go to page keyboard flow (Enter, Escape, focus return, Ctrl+K, filter), axe on desktop and mobile, light rendering under a dark scheme on mobile.
- New `tests/app/overview.spec.ts`: axe, hidden chart table equals the summary, pause toggle, reduced motion (computed `translate` and `filter` of `.bento > *` are `none`, no `.is-counting`, no count overlay, gauge arcs final), zero state and failed-read state (axe-clean).
- `tests/app/analyst.spec.ts` `assertAccessible`: now awaits finite animations before running axe. The entrance fade legitimately made axe measure contrast mid-fade (false `color-contrast`). The assertions themselves are unchanged. No other test was changed.

## Verification actually run (worktree `claude/program`)

- `pnpm format:check` clean; `pnpm --filter @mediguard/web lint` clean; `typecheck` clean; `pnpm build` passes; `pnpm test:client` 369 pass, 0 fail.
- `tests/app` via `python -m scripts.app_e2e` (desktop 1440x1050 and iPhone 13): pass 1, `analyst.spec.ts` 60/60. After passes 2 and 3: shell + overview + session-visibility + sensors + inventory + analyst = 127 passed, 2 failed. One was the pre-fix axe-mid-animation case in `shell.spec.ts` (test wait added), the other a 429 rate limit in `analyst` mobile caused by running six specs through one API instance; both pass on a rerun (4/4). Other `tests/app` specs (audit, baselines, csv, identity, retention, settings, users and so on) were not rerun for these passes and need a full-suite run before release.
- `pnpm test:ui`: the stock config starts a dev server on port 3000, which belongs to the Codex checkout. It was not run as configured. The same `tests/browser` specs were run with a scratch config pointing at this worktree's server on 3010: 12 passed (the prototype is untouched).
- Axe against the live app (admin, 1440 and 390 reduced motion): 0 violations. `scrollWidth` equals the viewport at 1440 and 390 (a 716px overflow found in the first pass-3 build came from the hidden chart table inheriting `table { min-width: 680px }`, fixed with `.sr-only { min-width: 0 }`).
- Screenshots (ignored): `artifacts/ui-revamp/pass-1`, `pass-2`, `pass-3` (`overview-1440.png`, `overview-390.png`, `overview-1440-reduced.png`).

## Open

- Pass 4 (landing), pass 5 (live signals, 60s refresh), pass 6 (page adoption) remain. Other pages already pick up the new tokens through shared classes but have not been reviewed per page.
- The 320px reflow and 200% zoom checks are not yet in a spec.
- Port 3100 is shared with a Codex e2e run in another worktree; app runs here wait for it to be free.
