# c009 - UI revamp: review polish and pass 6 (page adoption)

Workstream U. Spec: `docs/claude-plans/ui-revamp.md` (section 5, "Opus review of passes 3b-5"). Scope: `apps/web` plus one new spec. No API, migration, contract or dependency change.

## What shipped

| Item | Commit | Content |
|---|---|---|
| Review polish | `e9a0c13` | Landing hero is top-aligned and carries a three-card fictional collage (green-gradient "Retained alerts", mini gauge, dark heartbeat timer) inside the first viewport at 1440x900, with a staggered scale/blur entrance that stops after it plays (no idle loop) and a visible "Fictional values, not live data." caption. The collage is `inert` and `aria-hidden`. The `.pv` preview block's alert tile uses the app's `--color-hero` gradient, the heartbeat tile uses the elapsed-timer layout (04:12) and the bars are taller and wider. Overview identity pills are capped at 68px and centred with an even gap. The unused `.sign-in-layout`, `.welcome-*` and `.network-figure` CSS is deleted. |
| Pass 6 | see Log | `pages.css` (shared adoption layer), modal focus trap (WT-001), table and nav scroll cues (WT-002), `bento-detail` on alert detail, skeleton rows in `Loading`, striped empty states, filter-pill disclosure summaries, row hover, dialog enter/exit, staggered first-load entrance, new `tests/app/dialogs.spec.ts`. |

## Pass 6 design notes

- Page headers, filter cards, list cards, chips and press scale were already moved onto the new tokens in passes 1 and 2 (shared `.page-heading`, `.panel`, `.pill`, `.button`). Pass 6 therefore adds the missing pieces instead of rewriting every page: a shared stylesheet, one hook, and a one-line wrapper in the alert detail.
- **Detail bento.** Alert detail panels sit in a 12-column grid: the rule-generated signal spans the row, evidence and event windows pair, related investigations spans the row. Cards align to the top so a short card never stretches. Below 1100px it is one column. Incident detail and device detail already use `.detail-grid` and `.activity-grid`; only their gap changed to the bento gap.
- **Empty states.** Any `.state-panel` without a role (the "no records" notices) gets a soft diagonal stripe. The stripe still means "not observed", never zero or safe, and the existing wording such as "This does not establish complete visibility" is unchanged. Loading and error panels keep their `status` and `alert` roles.
- **Skeletons.** `Loading` keeps its `role="status"` text and adds three `aria-hidden` shimmer rows, so every page load shows a skeleton. Under reduced motion the shimmer is a static tint.
- **Entrance.** Page sections rise in with opacity, 12px translate and 4px blur, at most four 100ms steps. Reduced motion keeps only the existing 150ms opacity fade. Sensor and segment cards stagger the same way. Dialogs enter with opacity/translate/scale (`@starting-style`, `allow-discrete`) and only under no-preference.
- **Preserved.** No selector, label, role or heading text relied on by `tests/app` was changed. Regions "Alert records" and "Human investigation records", `.table-scroll`, `.retention-heading svg` 36px archive icons, `.window-snapshot`, `.history-item` and the dialog focus-on-title behaviour are untouched.

## Walkthrough defects

- **WT-001 root cause.** Native `showModal()` lets Tab leave the page into the browser UI. Returning raises the window `focus` event, and `SessionProvider` re-verifies the session on `focus`, which remounts the workspace and discards the open dialog and its draft. The "dialog gone after 4 to 8 Tabs" symptom is that remount, not a close handler.
- **WT-001 fix.** `useModalFocusTrap()` (in `ui.tsx`, used once in `Workspace`) listens for Tab and Shift+Tab, finds the topmost `dialog[open]`, wraps focus between its first and last tabbable controls and pulls stray focus back inside. Escape still goes through each dialog's own `cancel` handler, which restores focus to the opener. Nothing discards a draft on Tab. Because it is one document-level hook it covers every dialog (workflow, device, baseline, configuration, Go to page) without editing them. `tests/app/dialogs.spec.ts` types a draft, tabs 12 times and shift-tabs 12 times asserting focus stays in the dialog, checks the draft, axe and that Escape returns focus to "Create manual investigation".
- **Residual.** A real window focus change (alt-tab and back) still re-verifies the session by design (`session-visibility.spec.ts` pins it). That can still end a draft. It is outside this fix and listed as a follow-up.
- **WT-002 fix.** `.table-scroll` shows edge shadows that appear only when there is more to scroll (`background-attachment: local` and `scroll`), and at 760px and below a sticky "Swipe sideways to see more columns →" line above each table. The nav pill strip gets a sticky "›" fade at its right edge. Tables keep `min-width: 640px` on phones so columns are readable, and `.pill` is `white-space: nowrap` so chips are never clipped mid-word. No content is removed or hidden.

## Boundaries

No data, authorization or contract change. No remediation, control or clinical wording was added. The collage and preview carry only fixed fictional values and say so.

## Verification actually run

- `pnpm format:check`, `pnpm --filter @mediguard/web lint`, `typecheck` clean; `pnpm build` passes; `pnpm test:client` 369 pass, 0 fail.
- Axe plus `scrollWidth` against the live dev app (admin, 3010): 0 violations and no horizontal page scroll on Devices, Sensors, Capture segments, Alerts, Incidents, Baselines, Network events, Users, Audit, Settings, alert detail, incident detail and device detail at 1440, 390 and 1440 with reduced motion (39 checks), and on the landing at 1440 and 390. Screenshots: `artifacts/ui-revamp/pass-6/<page>-1440.png`, `-390.png`, `-1440-reduced.png`, `landing-*.png` (ignored). The report is `artifacts/ui-revamp/pass-6/axe-report.txt`.
- App suite. A first single run of all 374 tests (`pnpm test:app`) ended with failures; after the machine hit low memory the specs were rerun in batches with `.venv/Scripts/python.exe -m scripts.app_e2e <specs>`.
  - First run found a real regression of mine: the staggered entrance faded opacity from 0, so axe measured `color-contrast` on mid-fade text (csv, retention and settings specs on mobile). The entrance now animates translate and blur only. After the fix: csv, settings, shell and dialogs 52 passed (4 skipped by design); audit, baselines, dns, identity 72 passed; analyst and retention without scenario flags 67 passed; inventory, investigation-holds, landing, overview, saved-filter-retention, saved-filters, sensors, session-visibility, users, volume-evidence 131 passed.
  - `analyst.spec.ts:625` (mobile) hit a 429 from the 120-per-minute investigation read budget in a batch, and `sensors.spec.ts:475` (mobile, live registration) hit "Session unavailable" at sign-in in a batch. Both pass alone on desktop and mobile (`-g` reruns). They are request-budget flakes of back-to-back runs, not UI changes: this pass adds no requests.
  - `retention.spec.ts:138/576` failed in plain runs because the seed lacks `metadata-v1-normal`. With `--retention-scenarios` the file passes (24 passed, 2 skipped). The mobile `:412` axe failure from the first run was the opacity regression above and passes now.
  - With `--volume-scenarios`, `volume-evidence.spec.ts` ran 20 passed, 2 failed (desktop "inconsistent volume range" and "zero_limit"). I could not diagnose these: right after that run the API stopped importing (the F1 DNS work in the same tree: `ImportError: cannot import name 'DnsAlert' from mediguard_api.dns.models`), so the log was overwritten and the `--positive-expiry-scenarios` and `--configuration-retention-scenarios` runs could not start (they were also run with the wrong spec pairing and are not valid evidence).
- Not run: the `--positive-expiry-scenarios` and `--configuration-retention-scenarios` suites with their own specs, a re-diagnosis of the two `volume-evidence` failures, and `pnpm test:ui` (port 3000 is Codex's).
- Because of those gaps row U stays WIP.

## Open

- Settings is still a single column of cards (the page is a long list of retention panels that live in separate components, two of them also edited by the F1 DNS work). A two-column bento there needs a wrapper in `workspace-settings.tsx` and was left for a follow-up to avoid a merge with that work. Users and Audit are unchanged single-column cards.
- Alt-tab refocus still re-verifies the session and can drop an open dialog draft (see Residual).
- `pnpm test:ui` was not run (it uses port 3000, owned by the Codex checkout).
