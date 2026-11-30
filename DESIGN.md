# Lumen interface system

The current look is the **Lumen identity** section below, which supersedes the earlier green palette (originally derived from a third-party UI reference that is not part of this repository). Mode: Operate. Primary workflow: find the signal, inspect evidence, record a human decision.

## Visual authority

Warm white/very light sage canvas, white panels, dark green-black text, restrained green navigation/actions, amber uncertainty and muted red for material warning/error. Preserve light mode even when the OS requests dark. No clinical screens or green “all devices secure” state. Reference: `references/Mediq – UI Mockup & Design System.html`; active adaptation: `references/mediguard-dashboard.html`. Preserve the original file for comparison.

## Tokens

Canvas #f5f7f5; panel #ffffff; ink #172b25; secondary #53665d; line #dce4de; green #246c48; green-soft #e5f0e7; amber #805000 on #fff0d2; red #9d3333 on #fae9e5. Validate text at 4.5:1 and nontext/focus at 3:1. Body 14px/1.55; table 13px minimum; headings 28–32px with -0.025em tracking. Prefer supplied Plus Jakarta Sans, self-hosted when used; safe system fallback for offline files. Numerals tabular; endpoints use monospace only where it helps parsing.

Spacing base 4px; related controls 8–12px; panel padding 24px; major regions 24–32px. Panel radius 16px, input/control 10px, small status pills fully rounded. Use borders for operational surfaces and a soft offset shadow only for floating menus/dialogs.

## Icons and interaction

Hugeicons free stroke icons, 24px navigation/actions and 36–44px summary/section symbols. Use one consistent stroke weight, decorative icons aria-hidden, and real labels for controls. Large icons complement readable text rather than replacing it. Buttons have 44px touch targets, visible focus, hover and disabled states.

The overview uses a clear navigation shell, scoped inventory/incident/sensor summaries, a central investigative alert table, and a visibility/identity side panel. Detail is an inline section/drawer with a clear back path and labelled evidence. Severity, evidence confidence, identity confidence, time quality and analyst status each have a distinct label.

## Responsive and states

At narrow widths stack regions, preserve reading order and use a bounded horizontal scroll for data tables. Never hide evidence or confidence to make the layout fit. Navigation wraps or scrolls accessibly. Include loading/empty/error/stale/unknown/unauthorized and no-baseline/no-coverage states. Reduced motion disables decorative transitions. Synthetic static values and mock actions are explicitly labelled; active mocks never pretend to call the backend.

The actual narrow workspace uses a zero-minimum grid track and sidebar so long
navigation or evidence cannot widen the viewport. Verify against the configured
browser viewport width; an already expanded visual viewport can hide overflow.
Investigation refreshes read the parent before remounting its evidence panels;
avoid starting child requests that the parent loading state immediately cancels.

Paged choices disable selection/navigation and announce loading until the requested
page is ready. Retain the selected scope and its independent policy/editor while
choice pages load; a placeholder is not evidence that no authorized choices exist.

## Revamp passes 1-3 (bento dashboard)

Source of truth: `docs/claude-plans/ui-revamp.md`. `globals.css` now holds primitive and semantic tokens (green and neutral scales, `--color-*`, radius, shadow rings, spacing, motion), and the legacy variables are aliases. The shell is a white frame with a rounded sidebar panel and body panel, pill buttons, circular arrow chips and a green gradient hero stat. The stripe pattern means "not observed or unknown", never zero or safe. All movement (entrance, count-up, bar grow, gauge sweep, icon swap, skeleton shimmer, dialog) runs only under `prefers-reduced-motion: no-preference`; press scale 0.96 is brief functional feedback and stays. See `docs/c007-ui-revamp-passes-1-3.md`.

## Lumen identity (ADR-0064, Wave 1)

Concept: light on blind spots; calm, precise, clinical-neutral (no clinical claims). Supersedes the green palette above. Tokens live in `apps/web/src/app/globals.css`: light canvas #f4f6fa, surface #fff, text #0f1b2d, secondary #4e5d73, accent #0b6e78 (text #0a5a62, indicator #0e8a96, glow #67e8f9), hero 135deg #0b1a33 > #0f3b57 > #0b6e78 with a glow at top right, charts #0e8a96 / #1b2945 / #67c6cf. Dark mode is a full token set under `prefers-color-scheme: dark` (guarded by `:root:not([data-theme="light"])`) and `:root[data-theme="dark"]`; the top bar toggle (light, system, dark) persists to `localStorage` key `lumen-theme` and an inline script in `layout.tsx` applies it before paint. Components use semantic tokens only; no hex literals outside `:root` (the MFA QR code stays black on white by design). Focus: 2px solid accent, 2px offset. Logo: `LumenMark`/`LumenLogo` (`components/lumen-logo.tsx`), `app/icon.svg`, `apple-icon.tsx`, `opengraph-image.tsx`. Build info in the sidebar and footer reads `NEXT_PUBLIC_LUMEN_VERSION` (package.json) and `NEXT_PUBLIC_LUMEN_BUILD` (short SHA, else "dev").

## Wave 2 additions

Topology map (sensor, capture segment, device; telemetry-gap node style, keyboard list view), investigation timeline (each entry names source event time or server record time), print-ready incident report, shared live-refresh switch with new-alert toast and Alerts badge, System status (unknown means "Not reported"), public `/security` page, help dialog (`?`, `g o/a/i/t`, tour replay), and `EmptyState` (icon, plain sentence, next action; never implies safety). The first-run tour skips its auto-open in automated browsers (`navigator.webdriver`). `LUMEN_DIST_DIR=.next-xxx` builds to a side directory so a build does not disturb a running dev server.
