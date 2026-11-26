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

The worktree uses its own Compose project `mgclaude`. Ports: Postgres dev 55440 (needs a move, see Environment), test 56441, API 8010, web 3010. See the Environment section once it is set up.

## Workstreams and status

Legend: TODO / WIP / DONE (commit) / BLOCKED (reason)

| # | Workstream | Status |
|---|---|---|
| E | Isolated worktree environment | DONE (88bec1f) |
| P | Feature plans (Opus) -> docs/claude-plans/features.md (ADR-0047..0059, migrations 0042..0049, order in file) | DONE |
| T | Existing-feature correctness verification (Haiku): run existing suites + walk the E2E guide; record every defect -> docs/claude-test-findings.md | TODO |
| F1 | MG-080 DNS enrichment + DNS rule (fixtures) | DONE (36eee37) |
| F1b | Unified signal alert family + DNS-001 migration (ADR-0060, 0044) — docs/claude-plans/signal-alerts.md | DONE (see Log; step 7 signal-evidence expiry open) |
| F1c | Signal-evidence retention: expiry markers, fences, recovery + offline checker for DNS and identity families (F1b step 7, R-036). After F2. | WIP (96f8ca9; c014, ADR-0061, migration 0046): backend, tests, OpenAPI/client, Settings UI committed; NOT yet run: web typecheck/lint/format/build, api:check, client tests, tests/app spec, and the wider regression (NET/SYS golden, signal, DNS, identity, retention, positive-expiry suites was ~60% through when stopped) |
| F2 | MG-081/098 DHCP/ARP identity + identity-change rules | DONE (f02e825, bcf7dab; c012; signal-evidence expiry for identity is F1c) |
| F3 | Synthetic PCAP source via header-only Zeek | DONE (f104073) |
| F4 | External AI provider adapter (mock, disabled; awaiting key) | DONE (a828bf0) |
| F5 | MG-089/094 multi-tenant onboarding and tenant lifecycle (local lab only; commercial tenancy gated) | DONE (15deebc, 10c7cbb; c016, ADR-0051, migration 0048) |
| F6 | MG-086 local MFA (TOTP) + OIDC lab | DONE (20dae38, 68f7987; c017, ADR-0052, migration 0049) |
| F7 | MG-087 sensor mTLS with local CA lab | DONE (7b61f67, b1bf948; c018, ADR-0053, migration 0050) |
| F8 | MG-102 secrets-provider abstraction + local lab | DONE (c218166) |
| F9 | MG-088 WORM/external audit anchoring (local object-lock lab) | DONE (951924e; c019, ADR-0055, migration 0051) |
| F10 | MG-067/103 off-host backup lab, DR runbook, measured local RPO/RTO | DONE (c7ac585; c020, ADR-0056) |
| F11 | MG-085/100 CMMS/NAC/LLDP synthetic import adapters (local lab only; external gate open) | DONE (73cf2a2, 05e1407; c015, ADR-0057, migration 0047) |
| F12 | MG-101 Linux appliance packaging + signed update lab | DONE (aefa12b, b688084; c021, ADR-0058) |
| F13 | MG-104 regulatory: documentation only (cannot be completed locally) | DONE |
| S | Capture segment edit/archive/restore (ADR-0062, migration 0052, c024), user-requested 25 Nov | DONE (9a5ecbf, merged) |
| U | Dashboard + new landing page UI/UX revamp, multiple passes until satisfied. VISUAL REFERENCE: references/dashboard-v2/reference-dashboard.webp (Donezo-style: light grey canvas, white rounded cards in a bento grid, deep-green primary with gradient hero stat card, pill buttons, rounded left sidebar with section labels and active green indicator, top search pill + icon buttons + profile, stat cards with arrow chip and delta line, pill/striped bar chart, semicircle gauge, list cards with status chips, dark-green promo/timer card). Map elements to MediGuard data truthfully (alerts, incidents, sensors, devices, baselines, visibility) — no fake project/team content, no clinical claims. Use the better-ui skill family at C:/Users/<user>/.agents/skills/better-* (exact motion/surface values). Purposeful animation: count-up stats, staggered entrance, chart bar grow, gauge sweep, live pulse on sensor heartbeat/new alerts, skeletons, press scale 0.96; all gated by prefers-reduced-motion; axe-clean; keep existing tests green. Landing page: public pre-login page with the same language (hero, how it works, boundaries/limitations stated honestly, synthetic-demo notice, sign-in CTA). | DONE (6886465; passes 1-7, see c009 and c013; every app spec run green, a few load-related 30 s timeouts passed on isolated rerun) |
| T2 | Fix pass for test findings | DONE (a6e09c3..d4c294a; c022, `docs/claude-test-findings/t2-results.md`; T3 fixed the 8 remaining legacy-upgrade failures; open: full integration pass on final SHA, B10 decision) |
| D | Demo readiness: `mg.py seed-demo-scenario`, demo environment, `docs/demo-video-script.md`, screenshots in `artifacts/demo/` | DONE (0e1bff9; c023) |
| AI-E | AI evaluation harness | DONE (2e7a314; c025; real-provider run gated on user key + MG-075 record) |
| AI-A | AI-A async assistance � DONE (SHA_PLACEHOLDER; c027, ADR-0063, migration 0056) |
| M | Merge codex/mg098-volume (identity consent, device erasure, audit epoch seals; ours renumbered 0045-0055) | MERGED (4ff5356); static gates green; full pytest not completed (memory kill, shared test DB); see claude-test-findings/merge-mg098.md |

## Resume procedure

1. Read this file and `git log --oneline -15`.
2. Check `git status`. Commit or finish any half-done increment after running its tests.
3. Take the next TODO or WIP item. Keep feature work that touches schema, migrations or the generated client sequential, to avoid migration-number collisions. UI work and testing can run in parallel.
4. Update this table and commit after each completed checkpoint.

## Log

- 2026-11-26 M merge codex/mg098-volume (4ff5356): Codex 0042-0044 kept, ours renumbered 0042-0052 -> 0045-0055, single head 0055; identity review keeps erased state + our dependencies (which also block device erasure); api check, lint/mypy, format, client 391/391, build green; foundation 17/17. Full pytest incomplete (memory kill, a concurrent runner on the same test DB); test DB moved to 56441 (55441 now in a Windows excluded port range). Open: segment updated_at rollback round-trip (from S). See merge-mg098.md.
- 2026-11-25 T4 (see t2-results.md): volume and positive-expiry lab failures fixed (page-in opacity fade sampled by axe, lab policy/state assumptions skipped explicitly, requestfinished race), app_e2e prints a redacted setup error; labs rerun green, test_ai_configuration flake did not reproduce 3/3.
- 2026-11-25 T3 (see t2-results.md): the 8 pinned-5e5a88e integration failures were legacy-schema test setup (sensor auth path reads tenants.lifecycle_state, absent at the old revision; the API 503 hid it and register() then lacked `source`). Fixed in test helpers only; no product migration change.
- 2026-11-25 D demo readiness (c023): `mg.py seed-demo-scenario` (idempotent, lab-only guard, real ingestion and worker paths, DNS-001/ID-001/ID-002, import suggestion, investigation, second tenant isolation check, audit anchor), env refs for MFA and the MinIO anchor lab, services restarted at head, `docs/demo-video-script.md` and screenshots. NET-004 volume alert not producible (API forbids back-dated limits); QA leftovers remain in the dev DB.
- 2026-11-25 T2 fix pass (a6e09c3..d4c294a): contract and upgrade-test pins re-baselined, wire samples for 34 new browser operations, in-place session re-verify on focus (B8), Settings columns (B11), MinIO lab re-pinned to a 17-day-old build, app harness fixes; B9 is dev-only StrictMode, B10 needs a decision. Gates in t2-results.md; the full integration suite was re-run per affected file, not end to end. See c022.
- 2026-11-24 F9 WORM audit anchoring lab: ADR-0055, migration 0051 (append-only audit_anchors), pinned lab-worm MinIO profile (digest; upstream tags unavailable), SigV4 client, Ed25519-signed chained anchors, `mg audit-anchor` and `audit-verify-anchor` (bucket-alone verification; detects rewrite, truncation, missing anchor, overwrite, signature tamper), GET /audit/anchors and `anchor_status` on /audit/verify, anchor block on the Audit page (browser spec, axe clean), real-MinIO lock test run, c019, R-043. Open: independent custody, TSA, key rotation, worker schedule, wire samples.
- 2026-11-24 F10 off-host backup lab: ADR-0056, `mg backup-offhost` (exported snapshot, AES-256-GCM, separate versioned COMPLIANCE bucket, posture check) and `mg restore-drill` (fresh owned DB, exact counts/indexes, recovery verifier, chain and F9 anchor check, always-drop cleanup, p50/p95), DR runbook, c020, R-044. Local measured RTO p50 2.82 s / p95 2.92 s on 9,520 rows (local lab only; not an agreed RPO/RTO). Open: managed custody, owners, policy, agreed RPO/RTO, schedule and backup-age alert.
- 2026-11-25 F12 appliance packaging and signed update lab: ADR-0058, `infra/appliance/` (pinned image def, 4 hardened systemd units + target, refs-only env, installer that refuses live capture), Ed25519 signed manifest and `mg appliance-update --verify|--apply|--rollback` (F10 backup first, health-check rollback). Natively 30 tests pass; systemd-analyze, shellcheck and the update tests ran in Linux containers; backup/migrate/health/DB restore are injected fakes in tests, no real appliance, image build or systemd start. Local lab; HA/fleet, capture approval and failover proof gated. Open: key custody, revocation, image scan/SBOM, manual DB cutover.
- 2026-11-24 F7 sensor mTLS lab: ADR-0053, migration 0050 (sensor_certificates; MFA seal check widened), `cryptography==50.0.2` pinned and locked (pip-audit clean), `mg lab-ca`, pinned loopback TLS proxy with HMAC-signed fingerprint header trusted only from the loopback peer, CSR issue/list/revoke (EC P-256/P-384 or RSA 3072-4096), required certificate-plus-bearer mode, forwarder `--tls-*`, administrator certificate panel (browser spec, axe clean), MFA seal moved to AES-256-GCM v2 with v1 re-seal on use and `mg mfa-reseal`, OIDC RS256/JWKS for the loopback lab issuer, c018, R-042. Open: no OCSP/CRL or HSM, lab proxy only, deployment-wide mode, MFA key rotation, wire samples for new browser operations.
- 2026-11-24 F6 local MFA + OIDC lab: ADR-0052, migration 0049 (factors, recovery codes, challenges, providers, external identities, tenants.mfa_required), no session before the second step, TOTP drift/replay/brute-force limits, F8-keyed sealed secrets, tenant MFA policy, OIDC code flow (PKCE/state/nonce, HS256 loopback issuers, tenant-scoped (issuer, subject) mapping, never admin), provider admin, QR enrollment, challenge/enrollment/SSO UI, Account security page, sweep extended, c017. Open: AES-GCM and RS256/JWKS (with F7), wire samples for 19 new operations, MFA key rotation, no live Compose IdP.
- 2026-11-24 F11 synthetic CMMS/NAC/LLDP file imports: ADR-0057, migration 0047 (batches with per-tenant digests, effective-dated attributes with source and confidence, binding suggestions), closed versioned CSV/JSON contracts with 02: MACs and no person fields, dry-run diff then idempotent apply, formula-safe export, NAC suggestions inert until an administrator approves each (resolver untouched), external_import_days retention period plus device pin, wizard and imported-attributes panel, c015. Open: expiry of imported rows; wire-contract test still lacks F1c operations; stale pinned counts in test_openapi_contract; retention.spec expects a metadata-v1-normal source.
- 2026-11-24 F5 tenant lifecycle: ADR-0051, migration 0048 (lifecycle_state, append-only lifecycle events), CLI-only operator plane (tenant-onboard/suspend/resume, lab-only guard, one-time private credential bundle), suspension refuses login, sessions and sensor credentials, GET/PATCH /api/v1/tenant, Settings profile and suspended screen, OpenAPI-generated cross-tenant sweep (no isolation defects found; mutation-checked), c016. Open: sweep cannot seed retention executions; operator auth is the OS account; test_local_tasks web-port test fails on the agent environment variables.
- 2026-11-24 U pass 7 (72bba3d, 6886465): list-page stat strips from loaded data, compact filter/saved-filter toolbar, Settings/Users/Audit two-column bento with dark audit-chain card; volume-evidence failures traced to load timeouts and a spec response-body race (not UI); positive-expiry lab, configuration-retention lab, dns and full app suite run green in batches; screenshots in artifacts/ui-revamp/pass-7 (c013).
- 2026-11-24 F2 passive DHCP/ARP identity + ID-001/ID-002: ADR-0048, migration 0045 (observations, effective-dated hardware bindings with revisions, evaluations with witness snapshots, off-by-default workspace and sensor opt-ins, passive_identity_days), resolver precedence static > dhcp_lease > arp_observation with ambiguity (NET-001..004 untouched, golden test green), unified signal path only, MAC withheld for viewers, forwarder --identity-fixture, bindings panel, method badge and identity evidence renderer, c012. Open: identity expiry/fences (F1c).
- 2026-11-24 F1b unified signal alerts: ADR-0060, migration 0044 (DNS-001 moved into signal_* tables with IDs kept), kind=signal across lists, evidence (names withheld for viewers), workflow, hold, retirement, manual attach, CSV, bundle, assistance, saved filters and dashboard; DNS alert endpoints and panel removed; NET/SYS golden reads recorded on 0043 and identical. 113 operations. See c011. Open: signal-evidence expiry/fences/recovery (step 7), dns.spec not run.
- 2026-11-24 U review polish (e9a0c13: landing hero collage, preview tiles, capped Overview pills, dead CSS removed) and pass 6 page adoption (ffdd5aa, a0fc4d8: shared pages.css, modal focus trap fixing WT-001, table and nav scroll cues fixing WT-002, skeleton rows, striped empties, alert detail bento, staggered entrance, dialog enter; new dialogs.spec.ts). Axe 0 on every page at 1440, 390 and reduced. App specs green in batches except `volume-evidence` (2, undiagnosed); see c009. Row U stays WIP.
- 2026-11-24 F1 synthetic DNS enrichment + DNS-001: reserved-name allowlist contract, migration 0043, off-by-default workspace switch plus sensor opt-in, idempotent ingest, analyst reads and observed_names, approved_domain baselines, low-severity DNS-001 alerts with evidence, dns_observation_days policy period, forwarder --dns-fixture, admin/alert/baseline UI, ADR-0047, c007. Open: DNS purge execution, unified alert/incident integration. Zeek DNS analyzer still gated.
- 2026-11-24 U UI revamp passes 3b-5: bento re-map, striped full-height chart, truthful gauge, framed shell, second-precision times (81c2803); public landing with synthetic preview, how it works, boundaries and demo notice (23471f4); live signals, 60s refresh with pause, count-up on change, skeleton lines (see c008). analyst 60/60 and shell/overview/session-visibility/users/landing 61/61; axe clean. Pass 6 open.
- 2026-11-24 U UI revamp passes 1-3: tokens and shared restyle (8081b77), app shell with grouped nav and Go to page (855f0a1), Overview bento with hero stat, pill bars, gauge, heartbeat card, motion gated by reduced-motion (2600227). New shell and overview specs; analyst, session, sensors and inventory specs green; axe clean. See c007. Passes 4-6 open.
- 2026-11-24 F3 reviewed synthetic-PCAP source: pcap-v1 catalog with digests and zero-payload assertion, migration 0042, `reviewed_pcap` registration for `pcap_replay` sensors, `mg pcap-source <catalog_id>`, forwarder `--pcap-catalog`, sensor provenance badge, ADR-0049, c006. Pinned Zeek image absent here: no native run; NET-003 tests use a labelled test-double log.
- 2026-11-23 F8 MG-102 secrets provider: env/file/lab-kv refs, sensor-pepper and session key rings with grace, `mg.py secrets-rotate`, ADR-0054, c004, optional pinned OpenBao lab compose. Pre-existing unrelated failures: 2 openapi tests + 1 worker_cli test (see c004).
- 2026-11-23 F4 external AI adapter: AssistProvider protocol, Gemini refactor, OpenAI Responses adapter (strict schema), mock (transport + loopback), ai_provider/model/key_ref/review_id settings failing closed without an MG-075 review record, ADR-0050, c005. No routes changed. Gated: user key, review record, live egress.

## Conventions

- Program checkpoint docs use the `docs/cNNN-*.md` prefix, so they don't collide with Codex's numeric `docs/NNN-*.md` sequence.

## Environment

Compose projects `mgclaude` (dev DB) and `mgclaude-test` (test DB). Ports: dev Postgres 55440, test Postgres 56441, API 8010, web 3010. All bound to 127.0.0.1. `AI_ENABLED=false`.

Windows reserves 55249-55648 on this machine, so 55441 cannot be bound: the test DB moved to 56441 (set in the ignored `.env.test`; the backup tooling allows 56441-56449 as lab ports). The dev DB port 55440 is inside the same reserved range, so it needs a move before the next `infra-up` (not changed here; `.env` untouched). The seed CLI and tenant operator treat 55440-55449 as the per-worktree dev range, so check their port lists before choosing the new port.
Ports and project names are configuration (defaults unchanged): `DB_HOST_PORT`, `TEST_DB_HOST_PORT`, `MEDIGUARD_API_PORT`, `COMPOSE_PROJECT_NAME` in the ignored `.env`/`.env.test`; `scripts/bootstrap_env.py` generates them from `MEDIGUARD_DB_PORT`, `MEDIGUARD_TEST_DB_PORT`, `MEDIGUARD_API_PORT`, `MEDIGUARD_WEB_PORT`, `MEDIGUARD_COMPOSE_PROJECT`. The seed CLI also accepts dev DB ports 55440-55449.

Files (never commit): `.env`, `.env.test`. Generated demo credentials: `data/generated/local-demo/credentials.json` (ignored). Logs: `.tools/logs/`. Local uv: `.tools/uv/bin/uv.exe` (picked up by `mg.py`).

Run from the worktree root in Git Bash. `mg.py web` and `doctor.py --services` import the API package, so use the venv Python:

```bash
PY=.venv/Scripts/python.exe
# one-time setup
pnpm install --frozen-lockfile; .tools/uv/bin/uv.exe sync --locked --all-packages
MEDIGUARD_DB_PORT=55440 MEDIGUARD_TEST_DB_PORT=56441 MEDIGUARD_API_PORT=8010 MEDIGUARD_WEB_PORT=3010 MEDIGUARD_COMPOSE_PROJECT=mgclaude   sh -c 'python scripts/bootstrap_env.py && python scripts/bootstrap_env.py --test'
# start
python scripts/mg.py infra-up; python scripts/mg.py infra-test-up
python scripts/mg.py db-migrate; python scripts/mg.py seed-demo    # first time only
mkdir -p .tools/logs
nohup $PY scripts/mg.py api > .tools/logs/api.log 2>&1 &
nohup $PY scripts/mg.py worker-follow > .tools/logs/worker.log 2>&1 &
nohup $PY scripts/mg.py web > .tools/logs/web.log 2>&1 &
$PY scripts/doctor.py --services
# stop (this worktree only; volumes preserved)
python scripts/mg.py infra-down; python scripts/mg.py infra-test-down
# then end the uvicorn, detection worker and next dev processes started from this worktree
# test (reads TEST_DATABASE_URL from .env.test -> 127.0.0.1:56441)
python scripts/mg.py test-db        # PostgreSQL gate
python scripts/mg.py test           # non-DB
```

`mg.py test-db` picks its database from `TEST_DATABASE_URL` (process env first, then `.env.test`), see `tests/conftest.py`; this worktree's file points to 56441.
- 2026-11-24 F1c signal-evidence retention (WIP): migration 0046, assessment/approval/fences/erasure/purge/recovery for DNS and identity, 9 new API operations, Settings panel, ADR-0061, c014, R-036 mitigated. Targeted tests green (new file 9 tests, migration, positive-expiry storage/plan, schema health); wider regression and web gates still to run.
- 2026-11-25 Demo DB reset: dev DB of Compose project mgclaude (volume mgclaude_mediguard_pgdata) removed and re-seeded (migrate to head, seed-demo, seed-demo-scenario); no QA leftovers; MinIO anchor for tenant synthetic-lab refused (anchor_object_conflict, WORM object from the old chain).
- 2026-11-25 Demo refresh after capture-segment merge: dev DB migrated to 0052, API/worker/web restarted on 8010/3010, doctor ready; audit anchor moved to fresh WORM bucket (AUDIT_ANCHOR_BUCKET in ignored .env, old bucket and MinIO untouched) and both tenants anchor; demo_screenshots.mjs gained DEMO_OUT_DIR, segment edit and revision-history shot, no empty-form validation tooltip; fixed two stray U+FFFD separators in audit.tsx and visibility.tsx; reset checklist and script updated; 23 screenshots in artifacts/demo/final/.
- 2026-11-25 AI-E AI evaluation harness (c025): 31 synthetic cases built through the real assembler, scorer (citation, fabrication, coverage, forbidden content, injection, schema, consistency, latency, errors) with reviewed-proposal thresholds, `mg.py ai-eval --provider local|mock|openai|gemini`, reports in gitignored artifacts/ai-eval/. Local and mock `ok` pass; all faulty mock modes are caught. Real providers refused without F4 gates and `--confirm-egress`; no real-provider numbers exist.
- 2026-11-26 AI-A async assistance (c027) verified on the merged tree: all scoped PostgreSQL suites and 1096 API unit tests pass; fixed JSONB none_as_null on ai_assistance_jobs and the wire-contract test for GET assistance; whole-repo secret scan still reports 72 heuristic findings on synthetic fixtures.
