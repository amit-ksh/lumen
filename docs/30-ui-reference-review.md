# UI reference adaptation and verification

Issue MG-096. Scope FR-017/020, NFR-007 and ADR-0001/0006/0010; design preparation only, not implementation of the analyst APIs. Date: 5 November 2026.

## Reference evidence and decision

Read the complete supplied Mediq HTML and visually reviewed a four-frame contact sheet from the supplied 12.9-second MP4. Both show the same light, green-accented workspace: rounded white surfaces, restrained pill navigation, large readable headings, structured lists/tables and a clear primary/secondary region. Their patient lists, appointments, treatment/vitals and clinical actions are outside MediGuard's product truth. The originals remain unchanged in Git.

The active [MediGuard mockup](../references/mediguard-dashboard.html) preserves that visual direction and uses the actual Hugeicons free outline library: 24px navigation/actions and 38px summary symbols (30px on narrow screens). Inline symbols and locally packaged Plus Jakarta Sans make the file usable offline; asset licenses are included in `references/assets/`. The dashboard remains light even under an OS dark preference.

It includes Overview, Devices, Sensors, Alerts, Incidents, Baselines, Audit and Settings design previews. Search/severity filters, evidence dialog, keyboard close/focus, local human note/status, baseline publish preview and state selector work. All actions state that they are local to the tab. Data uses fictional profiles and documentation IP ranges. Sensor heartbeat, coverage, identity, severity, evidence confidence and human status have distinct labels. Actual device detail/resource CRUD, auth/tenant controls, immutable DB audit and detection are still CP5–8 implementation work.

## Verification and correction

First batched desktop/mobile pass found a missing landmark around the prototype banner and mobile min-content overflow. One correction batch added the landmark, bounded the grid/table container, fixed banner grouping, added real font weights and synchronized prototype incident counts/status. The confirmation captures show document/body width exactly 1440px at desktop and 390px on mobile; the data table scrolls inside its own container. Original reference assets were preserved.

`pnpm test:ui`: four tests pass across desktop Chromium and mobile Chromium. They cover evidence IDs/confidence, Escape-close, search no-result state, stale/error/retry, safe literal rendering of an HTML-shaped note, viewer-disabled mutation preview, preserved historical baseline evidence, focus after navigation, forced-light theme and no document overflow. Axe reports no violations in the tested overview state on both viewports. This is not a claim of full production WCAG conformance or server-side authorization.

The Impeccable mechanical detector ran once. Its HTML parser dependencies were unavailable, so it used degraded regex analysis and could not assess selectors/custom properties/computed contrast. It flagged a dark-glow warning on an offset toast shadow; actual rendering is light, with a downward soft shadow rather than a halo. The visual review and browser Axe checks supplement that limited detector; the warning and limitation are not hidden.

Local ignored evidence: `artifacts/reference-sheet.png`, `artifacts/dashboard-desktop-verified.png`, `artifacts/dashboard-mobile-verified.png`, `artifacts/design-detector.json`. These are local development evidence, not release artifacts or telemetry. Reproduce via the browser tests and local preview; no external site was deployed.

## Artifact workflow

`pnpm prototype:sync` copies the maintained reference and font assets to ignored web public outputs. `pnpm dev` and `pnpm build` run that sync first; source HTML stays unchanged once symbols are materialized. Open `/prototype.html` from the local web server or open the reference HTML directly. Keep this prototype separate from claims about the later authenticated application.
