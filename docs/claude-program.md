# Claude program handoff (branch `claude/program`)

Worktree: `D:\personal\apps\mediguard\.claude\worktrees\program`, based on `codex/mg098-volume` at `79a88ce` (schema 0041).
Codex works independently on release gates elsewhere. Do not touch the main checkout, its services (port 5432 `mediguard-db-1`, 3001, 8000) or Codex worktrees.

## User authorization (23 Nov 2026)

- DNS enrichment (MG-080) and DHCP/ARP passive identity (MG-081/098): **approved**. Synthetic fixtures only, off by default, new ADRs, explicit field allowlist, privacy/retention, no payload.
- External AI: the user **will supply a repository-specific key later**. Build the provider adapter against a local mock until then. It stays disabled and never reads keys from other repos or global stores.
- Capture: **approved** reviewed synthetic-PCAP source through header-only Zeek. Live-interface capture stays gated. Payload inspection is permanently out of scope.
- Externally gated items (customer contracts, independent assessment, regulatory conformity, managed off-host custody) get **local-lab** implementations, marked "local lab only; external gate open". Never claim external qualification.
- Auto-resume: an in-session hourly heartbeat that resumes from this file.

## Models

- Opus: planning and review.
- Sonnet: implementation.
- Haiku: testing existing features and recording issues.

## Isolation

The worktree uses its own Compose project `mgclaude`. Ports: Postgres dev 55440, test 55441, API 8010, web 3010. See the Environment section once it is set up.

## Workstreams and status

Legend: TODO / WIP / DONE (commit) / BLOCKED (reason)

| # | Workstream | Status |
|---|---|---|
| E | Isolated worktree environment | TODO |
| P | Feature plans (Opus) -> docs/claude-plans/features.md (ADR-0047..0059, migrations 0042..0049, order in file) | DONE |
| T | Existing-feature correctness verification (Haiku): run existing suites + walk the E2E guide; record every defect -> docs/claude-test-findings.md | TODO |
| F1 | MG-080 DNS enrichment + DNS rule (fixtures) | TODO |
| F2 | MG-081/098 DHCP/ARP identity + identity-change rules | TODO |
| F3 | Synthetic PCAP source via header-only Zeek | TODO |
| F4 | External AI provider adapter (mock, disabled; awaiting key) | TODO |
| F5 | MG-089 multi-tenant onboarding/admin | TODO |
| F6 | MG-086 local MFA (TOTP) + OIDC lab | TODO |
| F7 | MG-087 sensor mTLS with local CA lab | TODO |
| F8 | MG-102 secrets-provider abstraction + local lab | TODO |
| F9 | MG-088 WORM/external audit anchoring (local object-lock lab) | TODO |
| F10 | MG-067/103 off-host backup lab, DR runbook, measured local RPO/RTO | TODO |
| F11 | MG-085/100 CMMS/NAC/LLDP synthetic import adapters | TODO |
| F12 | MG-101 Linux appliance packaging + signed update lab | TODO |
| F13 | MG-104 regulatory: documentation only (cannot be completed locally) | DONE |
| U | Dashboard + new landing page UI/UX revamp, multiple passes until satisfied. VISUAL REFERENCE: references/dashboard-v2/reference-dashboard.webp (Donezo-style: light grey canvas, white rounded cards in a bento grid, deep-green primary with gradient hero stat card, pill buttons, rounded left sidebar with section labels and active green indicator, top search pill + icon buttons + profile, stat cards with arrow chip and delta line, pill/striped bar chart, semicircle gauge, list cards with status chips, dark-green promo/timer card). Map elements to MediGuard data truthfully (alerts, incidents, sensors, devices, baselines, visibility) — no fake project/team content, no clinical claims. Use the better-ui skill family at C:/Users/<user>/.agents/skills/better-* (exact motion/surface values). Purposeful animation: count-up stats, staggered entrance, chart bar grow, gauge sweep, live pulse on sensor heartbeat/new alerts, skeletons, press scale 0.96; all gated by prefers-reduced-motion; axe-clean; keep existing tests green. Landing page: public pre-login page with the same language (hero, how it works, boundaries/limitations stated honestly, synthetic-demo notice, sign-in CTA). | TODO |
| T2 | Fix pass for test findings | TODO |

## Resume procedure

1. Read this file and `git log --oneline -15`.
2. Check `git status`. Commit or finish any half-done increment after running its tests.
3. Take the next TODO or WIP item. Keep feature work that touches schema, migrations or the generated client sequential, to avoid migration-number collisions. UI work and testing can run in parallel.
4. Update this table and commit after each completed checkpoint.

## Log

## Conventions

- Program checkpoint docs use the `docs/cNNN-*.md` prefix, so they don't collide with Codex's numeric `docs/NNN-*.md` sequence.
