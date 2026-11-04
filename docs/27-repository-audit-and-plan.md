# Repository audit and plan review

Audit date: 5 November 2026. Issue: MG-001. Baseline: `da9548d`.

## Scope and authority

This review implements prompt 00 and the user's additional authorization to prepare the environment, update the HTML mockup, convert prompts into skills, and commit completed checkpoints. It does not declare the application implemented. All P0, P1 and P2 commitments in [scope](01-product-scope.md) remain in the [roadmap](28-implementation-roadmap.md). Existing boundary-changing features remain conditional on their original approvals. Zero defects cannot be promised; executable evidence and explicit release blockers replace that promise.

## Current-state inventory

The supplied folder contained 49 files: AGENTS.md, README, CONTENTS, 27 numbered documents, traceability, eight accepted ADRs, five prompts, three templates, one 27,177-byte reference HTML and one 11,567,434-byte MP4. No Git metadata, apps, manifests, lockfiles, migrations, fixtures, tests, CI, environment files or launch commands existed. `git status --short` initially failed with “not a git repository”. The supplied assets were preserved in the first commit; no previous codebase or architecture was replaced.

Inspected: every supplied Markdown document, all five prompts, templates, reference HTML source and reference media inventory. Reference video visual inspection is recorded separately with the UI checkpoint; inventory alone is not visual review. CONTENTS pointed to a nonexistent `codex-prompts/` directory; the actual directory is `prompts/`.

Machine observations: Windows/PowerShell, Git identity already configured, Node 22.16.0 and pnpm 10.33.4 through Volta, Python 3.13.1, uv 0.6.10, Docker CLI 29.8.0 and Compose 5.5.1. WSL2 Ubuntu 26.04.1 exists. Docker Desktop and WSL distros were initially stopped; the engine was unreachable. Sandbox-only Node/WSL checks produced permission errors; an approved read verified the actual installations. No listener was reported on 3000/8000/5432 in the initial restricted check; that is not proof that the entire host has no running services. No application tests could run at baseline because none existed.

## Review iterations

Three sequential desk reviews were performed against the original pack. These are the same agent's reviews, not independent assurance. Each pass checked a different failure surface; implementation will still need adversarial tests and human review.

| Pass | Findings | Resolution / remaining proof |
|---|---|---|
| 1: scope and coverage | P1/P2 features scattered across scope/backlog; retention and restore appear both after MVP and in release gates; role/user/settings APIs absent; no implementation exists | Roadmap preserves every feature and adds missing issues; local restore evidence precedes release, full retention policy remains P1. Every requirement is marked planned until tested |
| 2: correctness and security | UID alone cannot dedupe newly generated Zeek replay; partial acceptance/checkpoints unspecified; baseline/mapping history, late arrivals, failure predicates, job recovery, tenant FKs and audit concurrency unspecified | ADR-0009 and contract amendments specify source identity, acknowledgements, historical snapshots, deterministic windows and transactional durable jobs. Corresponding tests are required before implementation acceptance |
| 3: operations and UX | Default Zeek analyzers can inspect application content even if only conn.log is forwarded; connection logs can arrive after flow end; same-origin cookie/CSRF topology unspecified; reference has clinical content and automatic dark mode; environment commands imaginary | ADR-0010 keeps strict header-metadata policy; service remains nullable. ADR-0011 chooses same-origin auth and actual host path. Light monitoring mockup and explicit prototype states; doctor and checkpoint evidence distinguish prepared from verified |

## Conflict register

| ID | Conflict / failure mode | Decision / acceptance test | Issue |
|---|---|---|---|
| C-01 | Original fingerprint includes Zeek UID; a fresh PCAP run can generate new UIDs | Stable server-registered source session plus input content identity; replay identity independent of generated UID. Re-forward and re-run tests | MG-035, MG-090 |
| C-02 | A lost batch response or mixed rejection can skip records | Indexed per-record results after commit; advance checkpoint only across durable acknowledged/rejected records. DLQ contains reason/hash/offset, never original row | MG-032, MG-036 |
| C-03 | Crash between event commit and detection can lose alerts | DB outbox in same transaction; worker in monolith codebase; retry with DB uniqueness for alert/evidence/incident | MG-091 |
| C-04 | Baseline edits or remapping rewrite historical interpretation | Immutable effective-dated revisions; snapshot IDs in events/evaluations; concurrency version checks | MG-023, MG-040 |
| C-05 | Late/skewed events create different threshold results | Explicit event-time policy and deterministic replay clock; retain source time, quality and eligibility; no mixing server fallback into event-time windows | MG-043, MG-092 |
| C-06 | Repeated heartbeat polls create duplicate gap alerts | Server-time state machine, one alert per gap episode, recovery preserves history, new episode after recovery | MG-026, MG-044 |
| C-07 | tenant_id columns alone allow cross-tenant foreign keys | Composite tenant/resource FKs and tenant-bound repositories; negative reads/writes/nested references/cursors/worker jobs | MG-013 |
| C-08 | Concurrent audit appends fork chain or mutation commits without audit | Tenant chain-head lock/sequence, mutation + audit transaction, deterministic canonical encoding; tail deletion limitation documented | MG-062 |
| C-09 | Next/API origins lead to cookie and CSRF bugs | Same-origin `/api` proxy; opaque server-side sessions; CSRF + Origin verification on cookie mutations; role matrix | MG-020, MG-021 |
| C-10 | conn.log service detection and later DNS can inspect payload despite boundary | Strict L3/L4 Zeek profile; no L7 analyzers or inferred service. NET-002 still checks port/transport. DNS/SNI retained but blocked pending explicit boundary ADR | MG-030, MG-080 |
| C-11 | Capture-to-alert latency confused with commit-to-alert | Five-second target starts at DB commit; expose source/end/receive lag; long-lived flows may not be logged promptly | MG-093 |
| C-12 | Resolved incidents are silently reopened by new evidence | Deterministic bounded grouping; human status immutable; new qualifying episode creates a new incident with link | MG-046, MG-054 |
| C-13 | Retention deletes alert evidence or breaks audit verification | Entity-specific retention, evidence pinning/tombstones and audit epoch/archive policy; no blanket cascade | MG-066 |
| C-14 | “Zero error”, clinical screens or fabricated metrics imply assurance | Synthetic label, source/rule/confidence separation, no clinical content; dashboard mockup is visibly illustrative | MG-050, MG-057 |

## P0 gap analysis and plan

At the supplied baseline every FR-001–FR-020 and P0 NFR was **unimplemented**. Documentation is design intent, not passing acceptance. The [complete requirement matrix](traceability-matrix.md) maps every FR/NFR to issues and required evidence. [Roadmap](28-implementation-roadmap.md) orders the issues, records all retained later features, and defines checkpoint gates. [Implementation state](implementation-state.md) records what actually ran.

Immediate order: baseline commit → reviewed plan/ADRs → reusable project skills → pinned environment and verified boot smoke checks → light interactive mockup → contracts/migrations/auth → replay/ingestion/outbox → detection → analyst workflow → release hardening → all retained P1 work → conditional P2 integrations. Build safety/auth foundations before exposing data; prove one vertical slice before expanding the UI.

## Environment and technology decisions

Preserve ADR-0003: Next.js App Router/React/TypeScript/pnpm/TanStack Query, FastAPI/Pydantic/SQLAlchemy/Alembic/psycopg/PostgreSQL, Python forwarder/simulator, Zeek. Add Hugeicons for consistent large outline icons; semantic HTML and accessible primitives where required. Keep plain CSS tokens from the reference; a CSS framework is unnecessary for the mockup.

Use a supported Node 24 LTS patch, exact pnpm, supported Python 3.13 patch and a current uv pinned in repository tooling. Lock actual registry versions after resolution rather than inventing future versions. PostgreSQL 18 is supported upstream; pin a tested patch/digest. Verify Zeek release/profile in Linux before claiming sensor support. Native Windows at the existing `D:` path is the initial tested developer route; WSL remains the isolated sensor route. Do not move the user's workspace or install a second competing container engine.

Upstream references checked: [Node support](https://nodejs.org/en/about/previous-releases), [Next installation](https://nextjs.org/docs/app/getting-started/installation), [PostgreSQL support](https://www.postgresql.org/support/versioning/), [Zeek conn.log](https://docs.zeek.org/en/current/reference/logs/conn.html), [Zeek long-flow logging limitation](https://docs.zeek.org/en/lts/customizations.html), [Codex project skills](https://learn.chatgpt.com/docs/build-skills). Regulatory facts in document 14 were read but not legally revalidated; no compliance conclusion is made here.

## Remaining gates

No plan proves absence of future conflicts. ADR decisions need executable contract, PostgreSQL concurrency, crash/retry and browser tests as implementation lands. Zeek header-only behavior must be demonstrated against a pinned runtime before enabling capture. DNS/SNI, real data, external AI enablement, customer capture, device-side integration and production/regulatory claims retain explicit review gates. These conditions preserve scope while respecting AGENTS.md; routine work proceeds without waiting for the unavailable user.
