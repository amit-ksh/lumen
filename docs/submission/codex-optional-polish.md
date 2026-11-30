# Codex brief: optional polish before the QNX hackathon submission

Owner: Codex (model `gpt-6.2-sol`). Written by Claude on 2026-11-30. Deadline for the submission itself: 2026-12-15, 2:00 pm ET. These three items are **optional**: none blocks submission, so stop and report rather than take a risky shortcut.

## Ground rules (read first)

- Read `AGENTS.md`, `docs/README.md`, ADR-0064 (rename, frozen identifiers), ADR-0065 (QNX lab, tap) and `docs/qnx-lab-evidence.md` before changing anything. Product boundaries still apply: agentless, synthetic data only, no payloads, no unverified QNX claims, no clinical language.
- Work only in your worktree `.claude/worktrees/codex-polish` on branch `codex/lumen-polish` (branched from `claude/program`). Do not touch `main`, the `claude/program` worktree, its Compose project `mgclaude`, the `mgtap` project or the running `lumen-demo` stack.
- Isolated ports for anything you start: Compose project `mgcodex`, dev DB 56444, test DB 56445, API 8012, web 3012, demo stack project `lumen-demo-codex` on web 3022 / API 8022. Put these in your own ignored `.env` / `.env.test` (`python scripts/bootstrap_env.py` with `LUMEN_DB_PORT`, `LUMEN_TEST_DB_PORT`, `LUMEN_API_PORT`, `LUMEN_WEB_PORT`, `LUMEN_COMPOSE_PROJECT`). Never print or commit secrets, `.env` files or `data/generated/`.
- The machine is short on memory (a full pytest run was killed). **Do not run the full suite.** Run targeted tests for the files you change, plus `python scripts/mg.py lint`. Stop containers you started when done.
- Commit each item separately with a clear message once its checks pass. Do not push, do not merge into `claude/program`; Claude reviews and merges.
- Never fabricate results. Record the commands you actually ran and their output in the report.

## Item 1: shrink the demo web image (currently about 1.35 GB)

**Goal:** the `lumen-demo` web image under about 300 MB, same behaviour.

**Where:** `infra/docker/web.Dockerfile`, `infra/docker/web.Dockerfile.dockerignore`, `apps/web/next.config.*`, `infra/compose/demo.yaml`, `docs/run-with-docker.md`.

**Why it is big:** the runtime stage copies the whole workspace `node_modules` (dev dependencies, Playwright, build tooling) and the full `apps/web` tree.

**How:**
1. Enable Next.js standalone output (`output: "standalone"` in the Next config). Check that it does not break `pnpm --filter @lumen/web build` or the dev server for the normal (non-Docker) workflow; if it does, gate it behind an env var set only in the Dockerfile.
2. Runtime stage copies only `apps/web/.next/standalone`, `apps/web/.next/static` (to `.next/static` beside the server) and `apps/web/public`, then runs `node apps/web/server.js` (path depends on the monorepo layout; check what standalone emits). Keep `HOSTNAME=0.0.0.0`, `PORT=3000`, non-root user `65532`, and the pinned base image digest.
3. Keep the server-side proxy working: `/api/v1` and `/health` go to `http://api:8000` in the Compose network (`LUMEN_API_HOST`). Confirm the rewrites survive standalone mode.
4. Keep `NEXT_PUBLIC_LUMEN_BUILD` and `NEXT_PUBLIC_SITE_URL` build args.

**Done when:** `docker image ls` shows the new size; `docker compose -p lumen-demo-codex -f infra/compose/demo.yaml up --build` serves the landing page, login, dashboard and one API-backed page on 3022; `/health` through the web proxy is 200; `docs/run-with-docker.md` states the new size. Record before/after sizes.

## Item 2: QNX lab clock offset (pcap timestamps 28 to 36 minutes ahead)

**Goal:** tap events carry correct source times so Lumen no longer flags them `time_quality = skew_suspected` (threshold: source vs receive time differ by more than 120 s).

**Facts so far (from `docs/qnx-lab-evidence.md`):** the QEMU `filter-dump` timestamps were 28 to 36 minutes ahead of the WSL host clock (example: first packet 07:36:40Z in a dump opened 07:06:31Z). The offset varied between runs. The cause was not investigated.

**Where:** `qnx/scripts/start-qnx.sh` (installed as `~/qnx-vm/start-qnx.sh` in WSL2 Ubuntu; VM state in `~/qnx-vm/`), `scripts/qnx_tap_sanitize.py`, `scripts/qnx_tap_import.py`, `scripts/qnx_demo.py`, `docs/qnx-lab.md`, `docs/qnx-lab-evidence.md`.

**How (diagnose first, then fix at the source):**
1. Measure all three clocks at once: Windows (`powershell Get-Date -AsUTC`), WSL (`date -u`), and the guest (`ssh -p 2222 root@127.0.0.1 date -u`; lab password is in `scripts/qnx_demo.py` / `LUMEN_QNX_GUEST_PASSWORD`). Then start a short tap window and compare the first pcap timestamp with the wall time.
2. Candidate causes to test, in order:
   - WSL2 clock drift after host sleep. Fix with `sudo hwclock -s` or `wsl --shutdown` and recheck.
   - The QEMU dump timestamp clock source. Check whether `net/dump.c` in the installed QEMU uses the virtual clock rather than host wall time; if so, timestamps follow guest/VM time, and the RTC or `-rtc base=utc,clock=host` options matter.
   - The guest clock. QNX boots from the RTC; check the `-rtc` option in the QEMU command line.
3. Prefer a source fix (correct WSL clock, `-rtc base=utc,clock=host`, start-up time sync in `start-qnx.sh`). If the dump clock is truly independent, a measured, recorded offset in the sanitizer is acceptable only if: it is explicit (`--clock-offset-seconds`), written into `import.json` (`clock_offset_seconds`, plus how it was measured), covered by tests in `tests/test_qnx_tap_sanitize.py`, and documented. Never silently rewrite timestamps.

**Done when:** a fresh `python scripts/mg.py qnx-demo --mode burst --window 30` against your isolated stack produces events with `time_quality normal`, and NET-004 still fires. Update `docs/qnx-lab-evidence.md` with the verbatim measurement and the fix, and remove the skew caveat from `docs/qnx-lab.md` / `README.md` only if the fix is proven.

## Item 3: complete the dev demo seed (network alerts and audit anchor)

**Goal:** a freshly seeded dev database shows every demo element the video and README mention, from a single documented command sequence.

**Known gaps:**
- `seed-demo-scenario` cannot produce NET-004 (volume) because the API forbids back-dated baselines (`backdated_baseline` in `apps/api/src/lumen_api/baselines/service.py`; DB check `not_backdated`). That check is a product rule: **do not weaken it.** Instead make the scenario create the baseline at server time first, then ingest traffic whose source times fall after `effective_from`, or rely on the QNX tap path (`seed-qnx-lab` + `qnx-demo --mode burst`), which already raises NET-002 and NET-004 for real.
- The MinIO audit anchor step can be refused with `anchor_object_conflict` (`apps/api/src/lumen_api/anchoring/service.py`) when the WORM bucket holds an object from an older chain. After the rename a new bucket name is configured in the ignored `.env` (`AUDIT_ANCHOR_BUCKET`). Make the seed report the refusal clearly and document using a fresh bucket name; never delete or overwrite WORM objects.
- Verify the current state first: on your isolated dev DB, run `python scripts/mg.py db-migrate`, `seed-demo`, `seed-demo-scenario`, then list which alerts (NET-001..004, DNS-001, ID-001/002, SYS-001) and which anchors exist. Fix only what is actually missing.

**Where:** `scripts/demo_scenario.py`, `apps/api/src/lumen_api/demo/`, `scripts/mg.py`, `docs/run-with-docker.md`, `docs/demo-video-script.md`, `docs/submission/video-script.md`.

**Done when:** a clean `mgcodex` dev DB, seeded with the documented sequence, shows the expected alerts and a verified audit anchor (`python scripts/mg.py audit-verify-anchor` or the `/audit/verify` endpoint), the seed stays idempotent on a second run (no duplicate events or alerts), and the related integration tests pass.

## Report back

Write `docs/submission/codex-optional-polish-report.md`: per item, done / partial / not done, commits, files changed, the exact commands and results, open risks. Then stop.
