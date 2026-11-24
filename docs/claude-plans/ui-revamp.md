# UI revamp: bento dashboard and public landing (workstream U)

Status: plan only. Scope: FR-017/020, NFR-007, `DESIGN.md`, `docs/18-ui-design.md`. Visual reference: `references/dashboard-v2/reference-dashboard.webp`. Polish values follow `better-ui`, `better-layout`, `better-colors`, `better-typography`, `better-accessibility` and `make-interfaces-feel-better`.

The revamp changes how the app looks. It changes no data contract, no authorization rule and no product boundary. Every visible number comes from an existing API read. The page shows no trend arrows, "from last month" deltas, avatars, team members or projects. A zero is never styled as safe. Silence or a missing heartbeat is shown as a telemetry gap.

## 1. Design tokens

Colors were sampled with Pillow from the 1024×768 reference. Radii were estimated by eye and scaled to a 1440px layout. Where a reference color fails WCAG, the failing measurement is listed and an existing project token replaces it. The app has no dark mode: `DESIGN.md` keeps light mode under an OS dark preference, and `inventory.spec.ts` emulates dark mode and expects light. So no dark theme is added. Hex notation stays, to match `globals.css`.

```css
:root {
  color-scheme: light;
  /* primitives, sampled */
  --green-950: #08250e;  /* dark feature card */
  --green-900: #13452d;  /* deepest bar, gauge "stale" arc */
  --green-850: #1e4332;  /* hero gradient start */
  --green-800: #19603f;  /* hero gradient middle */
  --green-750: #1d734b;  /* primary button end; white 5.82:1 */
  --green-700: #1f7c56;  /* active indicator, primary chart; white 5.15:1 */
  --green-600: #2f7a57;  /* hero gradient end, clamped from sampled #4f987b (white 3.44:1 fails) */
  --green-500: #4f987b;  /* light chart tier; 3.44:1 on white meets the 3:1 graphic minimum */
  --green-100: #e5f0e7;  /* existing soft tint */
  --neutral-0: #ffffff;  --neutral-50: #f7f7f7;  --neutral-100: #e9eeee;
  --neutral-500: #67736d;  /* stripe ink, 4.94:1 */
  --neutral-600: #53665d;  /* secondary text; sampled #878988 is 3.52:1 and fails */
  --neutral-900: #172b25;
  --amber-700: #805000; --amber-100: #fff0d2;
  --red-700: #9d3333;   --red-100: #fae9e5;

  /* semantic: the only tier components use */
  --color-bg-frame: var(--neutral-0);
  --color-bg-canvas: var(--neutral-50);
  --color-bg-surface: var(--neutral-0);
  --color-text: var(--neutral-900);
  --color-text-secondary: var(--neutral-600);
  --color-accent-solid: var(--green-750);
  --color-accent-solid-hover: var(--green-800);
  --color-accent-soft: var(--green-100);
  --color-accent-indicator: var(--green-700);
  --color-accent-text: #245438;               /* 7.48:1 on soft */
  --color-hero: linear-gradient(135deg in oklab, var(--green-850), var(--green-800) 55%, var(--green-600));
  --color-button-primary: linear-gradient(90deg in oklab, #1e4e34, var(--green-750));
  --color-feature-bg: radial-gradient(120% 90% at 100% 0% in oklab, #0b3f19, var(--green-950));
  --color-feature-text-secondary: #9fd4b8;    /* 9.82:1 */
  --color-chart-1: var(--green-700); --color-chart-2: var(--green-900); --color-chart-3: var(--green-500);
  --pattern-gap: repeating-linear-gradient(135deg, var(--neutral-500) 0 1.5px, transparent 1.5px 6px);
  --color-warning-text: var(--amber-700); --color-warning-bg: var(--amber-100);   /* 6.08:1 */
  --color-danger-text: var(--red-700);    --color-danger-bg: var(--red-100);      /* 6.04:1 */
  --color-border-input: #7a8a82;  /* 3.63:1; current #b8c7bd is 1.76:1 and fails 1.4.11 */
  --color-divider: #e8ede7;
  --color-focus: #805000;         /* keep the existing 3px amber ring */

  /* radius: outer = inner + padding */
  --radius-panel: 40px;   /* main canvas panel: 24 card + 16 inset */
  --radius-sidebar: 32px; /* 16 nav item + 16 inset */
  --radius-card: 24px;    /* 12 row + 12 inset */
  --radius-row: 12px;  --radius-input: 12px;  --radius-pill: 999px;

  /* shadow: better-ui recipe, always over `border: 1px solid transparent` */
  --shadow-border: 0 0 0 1px oklch(0 0 0 / 0.06), 0 1px 2px -1px oklch(0 0 0 / 0.06), 0 2px 4px 0 oklch(0 0 0 / 0.04);
  --shadow-border-hover: 0 0 0 1px oklch(0 0 0 / 0.08), 0 1px 2px -1px oklch(0 0 0 / 0.08), 0 2px 4px 0 oklch(0 0 0 / 0.06);
  --shadow-overlay: var(--shadow-border), 0 16px 32px -12px oklch(0 0 0 / 0.18);

  /* spacing: 4px base */
  --space-1: 4px; --space-2: 8px; --space-3: 12px; --space-4: 16px; --space-5: 20px;
  --space-6: 24px; --space-8: 32px; --space-10: 40px; --space-12: 48px;
  --bento-gap: var(--space-4);

  /* type: Plus Jakarta Sans 400/500/600/700, already self-hosted */
  --text-display: 600 3.5rem/1.1 "Plus Jakarta Sans", system-ui, sans-serif;  /* -0.02em, landing */
  --text-h1: 600 2rem/1.2 "Plus Jakarta Sans", system-ui, sans-serif;         /* -0.02em */
  --text-stat: 600 2.75rem/1.1 "Plus Jakarta Sans", system-ui, sans-serif;    /* tabular, -0.02em */
  --text-h2: 600 1rem/1.3 "Plus Jakarta Sans", system-ui, sans-serif;
  --text-body: 400 0.875rem/1.5 "Plus Jakarta Sans", system-ui, sans-serif;
  --text-caption: 400 0.8125rem/1.4 "Plus Jakarta Sans", system-ui, sans-serif;
  --text-overline: 600 0.6875rem/1.3 "Plus Jakarta Sans", system-ui, sans-serif; /* uppercase, 0.05em */
  --text-chip: 600 0.75rem/1.2 "Plus Jakarta Sans", system-ui, sans-serif;

  /* motion */
  --ease-out: ease-out;                      /* press, enter, exit */
  --ease-emphasis: cubic-bezier(0.2, 0, 0, 1);
  --dur-instant: 100ms; --dur-fast: 150ms; --dur-base: 300ms;
  --dur-grow: 600ms; --dur-sweep: 900ms; --dur-count: 800ms;
  --stagger: 100ms; --stagger-word: 80ms; --press-scale: 0.96;
}
```

The legacy variables (`--canvas`, `--ink`, `--green`, `--panel`, `--secondary`, `--line`, `--soft`) become aliases of the semantic tokens in pass 1. Existing rules keep working while their components migrate.

Global rules:
- `-webkit-font-smoothing: antialiased` and `-moz-osx-font-smoothing: grayscale` are set once on `body`.
- Every changing number uses `tabular-nums`.
- Headings use `text-wrap: balance` and paragraphs use `pretty`.
- Hover styles live inside `@media (hover: hover)`.
- No rule uses `transition: all`.
- `Icon` gains a `strokeWidth` prop and `absoluteStrokeWidth`. It renders a 1.5px stroke next to 400-weight text and 2px next to 500–600-weight text, replacing today's fixed 1.7.

## 2. App shell

The layout uses three surfaces. `.workspace` is the white frame with `padding: 12px` and `gap: 12px`. Inside it sit a `.sidebar` panel and a `.workspace-body` panel, both on the canvas color. White cards sit inside the body panel. All existing class names stay.

**Sidebar** (`.sidebar`, 248px, `--radius-sidebar`, 16px padding). It holds the brand lockup and a "Synthetic lab" status dot. Below them, one `<nav aria-label="Main navigation">` contains two groups:
- `MENU`: Overview, Devices, Sensors, Capture segments, Alerts, Incidents, Baselines, and Network events for analyst/admin.
- `GENERAL`: Users, Audit and Settings, admin only.

The overlines are `<p aria-hidden="true">`, so they never become accessible names.

Items stay `<button aria-current>` with a 24px icon (2px stroke) and a 14px/500 label. The icons stop repeating `Layers01Icon`: `DashboardSquare01Icon`, `ComputerIcon`, `Radar01Icon`, `HierarchySquare01Icon`, `AlertCircleIcon`, `Briefcase01Icon`, `DocumentValidationIcon`, `Activity01Icon`, `UserGroupIcon`, `Clock01Icon`, `Settings01Icon`. All exist in core-free-icons 4.4.0.

The active item gets a 4×24px `--color-accent-indicator` bar at `inset-inline-start: -16px` (radius `0 4px 4px 0`), weight 600 and an accent icon. The change is instant, with no sliding, because navigation is high-frequency. Hover changes `background-color` over 100ms. Any count badge is `aria-hidden`, so names stay exact.

The footer feature card replaces "Download app". It uses `--color-feature-bg`, radius 16px and a 16px inset, and reads "Evidence for human review · Capture coverage and device availability are unverified". The "Design preview ↗" link is kept.

**Top bar** (`.topbar`, a transparent 72px row on the canvas). Left: `WorkspaceLabel` and the breadcrumb, unchanged. Middle: an optional (pass 2) pill button "Go to page" with `Search01Icon` and a `<kbd>Ctrl K</kbd>` hint (`⌘K` on macOS). It opens a native `<dialog>` that filters only the current role's nav destinations; it is navigation, not record search. Right: the round 44px "Verify session again" button, a 40px `aria-hidden` monogram from `display_name` (no photo), the name and role, and "Sign out".

**Mobile (≤760px):** the frame inset drops to 0 and the panels to radius 0. The sidebar becomes a top block with the brand and a horizontally scrolling pill strip that holds all nav buttons and peeks the next item by 24px. The nav stays visible and is never moved into a drawer: the mobile project clicks nav buttons directly. Overlines and the feature card are hidden.

## 3. Component inventory

| Reference element | MediGuard component | Data source |
|---|---|---|
| Gradient hero stat | `StatCard variant="hero"` "Retained alerts": total, "N network · N sensor visibility", chip "N medium · N low severity". At zero: "No retained alerts. Not evidence of complete visibility." | `useResource("monitoring_summary_api_v1_dashboard_summary_get")` → `alerts` |
| White stat cards | Human investigations (open, under review, unassigned); Registered devices (active, archived); Sensor contact (recent; stale, unknown) | same summary |
| Circular arrow chip | 36px `ArrowUpRight01Icon` button with a 44px hit area, named with today's link text ("Review inventory") | navigation callbacks |
| Delta line | Breakdown chip plus text. Never a trend. | summary |
| Pill bars, striped empties | "Retained event identity": Resolved (`chart-1`), Ambiguous (`chart-3`), Unknown (`--pattern-gap`). An always-visible value pill shows count and percentage. Footer: "Clock skew suspected: N". A visually hidden `<table>` repeats the values. | summary `events.*` |
| Semicircle gauge | "Sensor contact" arcs: recent (`chart-1`), stale (`chart-2`), unknown (pattern). Center: "3 of 4 sensors with recent heartbeat", no percentage. Caveat: "Heartbeat confirms receipt, not capture coverage." Zero sensors: a striped arc and "No sensors registered: no visibility." | summary `sensors.*` |
| Reminders card | "Visibility gaps": stale, unknown and clock-uncertain counts, plus an outline pill "Review sensor visibility" | summary `sensors.*` |
| Project list | "Recently recorded alerts", region "Recent alert signals". Each row: title, kind, separate Severity / "Evidence: …" / "Identity: …" chips, and a button "Review alert: {title}". Header pill: "All alerts". | `useResource("alerts_api_v1_alerts_get", { query: { limit: 5 } })` |
| Team list | "Open investigations": `Briefcase01Icon` tiles (no avatars), status chips Open (neutral), Under review (amber), Resolved (soft green; a human status, not safety) | `useResource("incidents_api_v1_incidents_get", { query: { status: "open", limit: 4 } })` |
| Dark timer card | "Sensor heartbeat": latest receipt (`<Time>`) and elapsed minutes (server `as_of` at fetch plus a local timer). A "Pause live time" toggle (`aria-pressed`) meets WCAG 2.2.2. When contact is stale: "Silence is a telemetry gap, not a safe state." | summary `as_of`, `sensors.latest_received_at` |
| Title and actions | h1 "Overview". The only filled action is "All alerts"; "Refresh" stays secondary. | — |
| Status chips | `.pill` at 24px. Color always comes with text; unknown also uses the stripe. | — |

The stripe means "not observed or unknown" everywhere: chart gaps, unknown identity, unknown contact. It never means zero or safe.

## 4. Overview bento

The DOM order matches the reading order at every width, with no `order` property and no reordering placement. The notice strip "Synthetic lab · Capture coverage unverified" stays verbatim under the heading. `.overview-stats` and each `section.overview-stat` keep their `h2` and `.metric-value`.

| Width | Grid | Rows |
|---|---|---|
| Desktop, content ≥1100px | 12 columns, 16px gap | 1: four stats, 3 columns each, hero first. 2: alerts list (6), visibility gaps (3), heartbeat card (3). 3: identity bars (5), gauge (4), open investigations (3). 4: "Metadata scope" `dl` (12, facts in 4 columns, `aria-label="Metadata scope and time"` kept). |
| Tablet, 761–1099px | 6 columns | Stats 2×2. Alerts list (6). Gaps and heartbeat (3 + 3). Bars (6). Gauge and investigations (3 + 3). Scope (6, 2 columns). |
| Mobile, ≤760px (tested at 390) | 1 column; stats in a 2-column grid at ≥360px | Same order. Stat values drop to 32px. Lists keep 44px rows. Tables scroll inside their own region. No horizontal page scroll. |

Card anatomy: 20px padding, `--radius-card`, `--shadow-border`. The header row holds an h2 and an optional outline pill. Row hover is inset 12px at `--radius-row`.

## 5. Other pages

Most of the adoption is a token restyle of shared classes: `.panel` becomes a card, and `.pill`, `.button`, `.icon-button`, `table`, `.state-panel`, `.visibility-note` and `dialog` all move to the new tokens. Markup changes stay small and preserve every name in §10.

| Page | Adoption |
|---|---|
| Devices | Toolbar card, then table card. Detail: 2-column bento of identity (confidence chip), peers, baseline history, alerts/incidents. 36px archive icons kept. |
| Sensors, Capture segments | Contact chips Recent / Stale / Unknown (striped) with icon and text; static dot; caveat "Healthy means heartbeat only". |
| Alerts | Filter card; table keeps region "Alert records". Detail bento: rule/version, evidence, time (source and receive separate), three distinct confidence chips. No remediation buttons. |
| Incidents | Overview status chips. Human actions, holds and retirement in cards; dialogs keep focus-on-title. |
| Baselines | Version history as a list card with chips. Dialogs restyled only. |
| Network events | Dense table, filters in a disclosure card, monospace endpoints, CSV tools unchanged. |
| Users, Audit, Settings | 2-column bento on desktop, 1 column on mobile. Audit chain results as chips; retention icons stay 36–40px. |

## 6. Landing page (pre-login)

**Route.** It lives at `/`. Today `SessionGate` renders the sign-in layout for every non-`ready` state, and `openSignIn()` in `tests/app/fixture.ts` navigates to `/` and waits for the heading "Sign in to your workspace". The landing therefore replaces only the left welcome panel. The existing `.sign-in-panel` (section "Workspace access") moves into the hero unchanged, including its checking, unavailable and login states. Signed-in users still see the workspace at `/`. The static landing sections are a server component passed into the client gate as `children`, so they add no client JavaScript. `/welcome` is not needed.

Structure (one `<main>`, one h1):
1. **Header:** brand; `<nav aria-label="Landing sections">` (never "Main navigation") with "How it works" and "Boundaries"; a link "Go to sign in" to `#sign-in` (a link, never a button named "Sign in").
2. **Hero:** 7 + 5 columns. Left: eyebrow "Agentless network monitoring · Synthetic lab", h1 "A clear view. A considered response.", one paragraph, the CTA. Right: the sign-in card, which follows the copy directly on mobile.
3. **Synthetic preview:** a `<figure>` with a miniature bento (hero stat, bars, gauge, alert list). Its contents are `inert` and `aria-hidden`, use fixed fictional values and contain no `<label>`. Caption: "Illustrative synthetic preview. Not live data, not your workspace." A "Pause preview" button sits outside the inert region.
4. **How it works:** four cards. Passive sensor (Zeek metadata from a mirror port, no device agent). Authenticated, idempotent ingestion. Deterministic versioned rules (severity, evidence and identity kept separate). Human investigation (notes, status, audit).
5. **Boundaries and limitations:** one icon card per line. No agent or target-image changes. Metadata only, never payloads. Alerts are investigative signals, not confirmed compromise. Silence is a visibility gap, not safety. No blocking, isolation or device commands. No clinical interpretation, compliance or certification claim. Optional AI drafts only, off by default.
6. **Synthetic-demo notice:** a dark band reading "Synthetic lab data only. Do not enter patient data, PHI or production captures."
7. **Footer:** the existing "Explore the design preview" link and "Synthetic metadata only".

## 7. Motion

Every movement, scale and blur runs only under `@media (prefers-reduced-motion: no-preference)`. Hidden states live in `from` keyframes with `animation-fill-mode: both`, so content stays visible if an animation never runs. Every state change also leaves a static cue in color, icon or text.

| Animation | Trigger | Properties | Duration / easing | Stagger | Reduced-motion fallback |
|---|---|---|---|---|---|
| Count-up stat | First summary load per session; values < 1000 only | `@property --mg-count` (`<integer>`) drives `counter()` in `.metric-value::after`. The real text has `color: transparent` until `animationend` removes `.is-counting`. | 800ms, `--ease-emphasis` | with card | Final number shown at once. The DOM text is always final, which keeps `toHaveText` correct. |
| Bento entrance | First Overview render after sign-in | opacity, `translateY(12px)`, `blur(4px)` | 300ms ease-out | 100ms by row, at most 4 steps | Opacity fade, 150ms |
| Bar grow | Chart enters | `scale: 1 0 → 1 1`, origin bottom | 600ms `--ease-emphasis` | 100ms per bar | Opacity, 150ms |
| Gauge sweep | Gauge enters | `stroke-dashoffset` from full arc to value | 900ms `--ease-emphasis`, 200ms delay | arcs in sequence | Final arc, opacity 150ms |
| Heartbeat pulse | A refetch returns a newer `latest_received_at` | ring `scale 1→2.4`, opacity 0.5→0 | 1600ms ease-out, 3 iterations (4.8s, under the 5s limit) | — | None; the updated time text is the cue |
| New-alert attention | A refetch adds an alert id not seen before (not on first load) | row `background-color` from accent-soft to surface, plus a persistent "New since refresh" chip | 1200ms ease-out, once | — | Chip only |
| Skeleton shimmer | A query is pending | `::after` `translate: -100% → 100%` | 1500ms linear, loops while loading | — | Static tint. The existing `Loading` text (role status) remains, and skeletons are `aria-hidden`. |
| Page transition | `navigation` key change (already remounts) | opacity only | 150ms ease-out | none (routine) | Same, since it is opacity only |
| Hover | Cards, rows, nav | `box-shadow` or `background-color` | 150ms / 100ms ease-out | — | Unchanged (color only) |
| Press | Every enabled button and pill | `scale: 0.96` on `:not(:disabled):active` | 150ms ease-out | — | Unchanged (brief functional feedback). A `.static` opt-out exists. |
| Icon swap | Pause/play toggles | both icons in the DOM; scale 0.25→1, opacity, blur 4→0 | 300ms `--ease-emphasis` | — | Opacity only |
| Landing hero | First paint, when state is `anonymous` or `unavailable` | h1 words, then eyebrow, paragraph, CTA and sign-in card; opacity/translate/blur | 300ms ease-out | 80ms per word, then 100ms per group | Opacity fade |
| Landing preview loop | Preview in view and tab visible | each synthetic row enters with the enter recipe, plus a heartbeat pulse | a new row every 6s | — | Starts paused. Visible "Pause preview" control. Stops offscreen through `IntersectionObserver`. |

`will-change` is added only if first-frame stutter is observed.

## 8. Library choice

No new dependency. Everything above is CSS (`@property`, keyframes, transitions, `@starting-style` for dialogs), inline SVG, and small React hooks: `usePrefersReducedMotion`, `useInView`, `usePrevious`. The stack already has React Query, Hugeicons 4.4.0/1.1.10, Plus Jakarta Sans 5.3.0 and `@axe-core/playwright`.

- `motion@12` was rejected. CSS covers the transitions, it would add a second motion system, and better-ui says not to add a library just for icon swaps.
- Charting libraries were rejected for three static marks.
- The React `<ViewTransition>` API was rejected because routes are client state, not Next routes.

## 9. Implementation passes

Every pass must pass: web `lint`, `typecheck` and `build`; `pnpm test:client`; `pnpm test:ui`; `pnpm test:app` on desktop 1440×1050 and iPhone 13 (390px); zero axe violations in each new state; `scrollWidth ≤ viewport` at 1440, 390 and 320; screenshots at 1440 and 390 in ignored `artifacts/`, taken with `reducedMotion: "reduce"` and `animations: "disabled"`. The reduced-motion assertion: under `reduce`, the computed `translate` and `filter` of `.bento > *` are `none`, `.metric-value` is final at once, and the gauge renders its final arc. Each pass updates `DESIGN.md`, `docs/18-ui-design.md` and `docs/implementation-state.md` with the commands actually run.

| Pass | Ships | Specific acceptance |
|---|---|---|
| **P1 Tokens and surfaces** | Tokens in `globals.css`; legacy aliases; shared classes restyled; shadow rings; press scale; input border at 3:1; `Icon` stroke prop | No markup changes. Every existing suite stays green. A screenshot diff review covers each page. |
| **P2 App shell** | Frame, sidebar groups and indicator, new icons, top bar, monogram, mobile pill strip, 150ms page fade, optional "Go to page" dialog | Nav names unchanged. Skip link still focuses `main`. Keyboard check of the dialog (Escape, focus return). New `tests/app/shell.spec.ts` covers axe on desktop and mobile. |
| **P3 Overview bento** | StatCard, bars, gauge, list cards, visibility gaps, scope card, skeletons, entrance, count-up | `.overview-stat`/`.metric-value` assertions in `analyst.spec.ts` pass. Zero, empty and error states are axe-clean. The chart's hidden table matches the summary. |
| **P4 Landing** | Server landing sections, hero sign-in card, synthetic preview with pause, boundaries, notice | `openSignIn()` and `session-visibility.spec.ts` pass (no "Workspace" label while checking). New `tests/app/landing.spec.ts` covers axe, 320px reflow, 200% zoom, the pause control and a reduced-motion paused preview. |
| **P5 Live signals** | Heartbeat feature card, pause toggle, pulse, new-alert attention, one polite live region. Optional 60s summary refetch while visible, which needs the user's decision. | A route-mocked refetch triggers the pulse once (3 iterations), with no pulse under `reduce`. The live region announces once. |
| **P6 Page adoption** | Devices, Sensors, Segments, Alerts, Incidents, Baselines, Events, Users, Audit, Settings | All `tests/app` specs pass. Per-page screenshots at 1440 and 390. Confidence chips are distinct. 36px archive icons are unchanged. |

The prototype (`references/mediguard-dashboard.html`, synced by `scripts/sync_prototype.mjs`, pinned by `tests/browser/prototype.spec.ts`) is left unchanged by these passes. If it is later aligned to the new tokens, that work edits its inline CSS, reruns `pnpm prototype:sync` and keeps its selectors.

**Follow-up issue (not in scope):** a bounded daily alert/event aggregate API would allow a 7-day pill chart. Days with no retained records would render striped and labelled as possible visibility gaps. It needs a contract, tests and tenant scoping.

## 10. Selectors and labels to preserve

- **Sign-in:** headings "Sign in to your workspace", "Checking your session", "Session unavailable"; labels "Workspace", "Username", "Password" (no other "Workspace" label on `/` while checking); exactly one button "Sign in"; "Check session again"; `.sign-in-panel h2`.
- **Shell:** navigation "Main navigation" with button names exactly Overview, Devices, Sensors, Capture segments, Alerts, Incidents, Baselines, Network events, Users, Audit, Settings and `aria-current="page"`; link "Skip to main content", `#main-content`, focusable `main`; buttons "Sign out", "Verify session again"; classes `.workspace`, `.workspace-body`, `.sidebar`, `.main-content`, `.topbar`, `.panel`, `.table-scroll`; light rendering under a dark color scheme.
- **Overview:** h1 "Overview"; `.overview-stats`; `.overview-stat` with h2 "Registered devices" / "Retained alerts" and a `.metric-value` whose text is always the exact count; text "Synthetic lab · Capture coverage unverified"; button "Refresh".
- **Records:** regions "Alert records" (Alerts page only) and "Human investigation records" with `tbody tr`; buttons `/Review alert/` and "Review investigation: {title}".
- **Shared:** `dialog`/`alert`/`status` role scoping (skeletons add no status role); "Information is unavailable", "Try again", "The response was not confirmed.", "The change was not accepted."; `.retention-heading svg` at 36px; `.note-source`, `.note-body`, `.formatted-note`, `.history-item`, `.history-block`, `.historical-policy`, `.window-snapshot`, `.csv-tools`, `.assistance-structure`, `.assistance-citations`, `#baseline-version`, `#prototype-volume`; the ≥8px gap between hold review and refresh buttons.

## Orchestrator decisions (23 Nov 2026)

- Pass 5 polling: **enable** a 60-second Overview summary refresh. Show a visible pause/resume control, stop refreshing when the tab is hidden, and respect the existing rate-limit budgets (no 429s in the app suites).
- The 7-day chart aggregate API is a follow-up issue after the revamp (UI-FU-1).

## Opus review of pass 3 (24 Nov 2026), against the reference image

Fix these in pass 3b before or together with pass 4:

1. **Bento balance.** Row 2 has large dead areas: the Visibility gaps card and the heartbeat card are mostly empty because the alerts list is 5 tall rows. Re-map to the reference grid:
   - Row 2: Retained event identity chart (wide, like "Project Analytics"), then Visibility gaps as a "Reminders"-style card (headline count plus one big green pill CTA "Review visibility gaps"), then Open investigations as a tall list card spanning rows 2–3 (like "Project").
   - Row 3: Recently recorded alerts as a compact list (like "Team Collaboration": at most 4 rows, one line each with status chips), then the Contact status gauge, with the Sensor heartbeat dark timer card compact under the investigations list (like "Time Tracker").
   - Cards in a row share a height, and no card has more than ~15% empty interior.
2. **Chart.** Only 3 bars plus 2 dashed "None" pills look sparse, and the chart leaves big blank space. Bars fill the card height. Zero or unknown values render as full-height **striped** pills, which match the reference's hatch pattern and the spec's "striped = unknown/not observed" rule, with the value tooltip chip above the active bar as in the reference.
3. **Gauge truthfulness.** "0 of 2" currently draws a solid dark full arc, which reads as 100% progress. Solid green covers only the recent portion. Stale shows as hatched (or a muted tone), unknown as the lighter hatch. The legend matches the arc.
4. **Shell.** The sidebar must run the full viewport height (sticky), with the dark promo card pinned at the bottom as in the reference. The top bar sits inside its own rounded light container, and the sidebar and main area share the outer white frame.
5. **Timestamps.** Show displayed times to the second (`2026-11-23 20:57:23 UTC`). Keep the exact value in `<time datetime>` and the title or tooltip. Microseconds are noise in cards.
6. Keep everything that already works: hero card, arrow chips, monogram, footer, honest copy, axe-clean, reduced motion.

## Opus review of passes 3b–5 (24 Nov 2026)

The Overview is accepted structurally. Remaining polish, to do in pass 6:

1. **Landing hero.** The left column has ~250px of dead space above the eyebrow, and the visual preview sits below the fold. Top-align the hero copy. Add a floating collage of 2–3 small preview cards (green gradient alert stat, mini gauge, heartbeat timer) beside or under the CTA, inside the first viewport, with a gentle staggered float-in and parallax-free idle motion that stops after the entrance. Keep the "Illustrative synthetic preview" label visible next to it.
2. **Landing preview block.** The "Retained alerts" tile uses a flat dark fill; use the same green gradient as the app's hero card. The heartbeat tile is mostly empty: show the elapsed-timer layout from the app card. Enlarge the identity bars to fill their tile.
3. **Overview chart.** Three very wide pills look heavy. Cap the pill width (about 64–72px) and centre the group with even gaps, the way the reference's pills look.
4. Remove the now-unused `.sign-in-layout`, `.welcome-*` and `.network-figure` CSS.

## Opus review of pass 6 (24 Nov 2026)

The landing page is accepted: the first viewport has the collage, the caption and a balanced sign-in. The Overview is accepted.

Pass 7 is queued until after F1b's web changes land, to avoid conflicting edits:

1. **List pages** (Alerts, Incidents, Network events, Devices, Sensors). Add a compact stat strip of 3–4 small stat cards with arrow chips (for example, counts by severity or status from the data already loaded; never invented trends) above the list, the way the reference's stat row looks. Collapse the large Filter and Saved-filters cards into one compact toolbar card: filter selects in a row, plus a saved-filter pill menu. Keep every label and selector the tests use.
2. **Settings, Users and Audit.** Two-column bento on desktop. Audit gets a chain-verification status card in the dark feature-card style.
3. Re-screenshot every page after pass 6's opacity fix, and finish the scenario suites (volume, positive-expiry, configuration-retention). Mark row U DONE only when the full app suite is green.
