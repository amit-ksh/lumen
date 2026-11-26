# c023 - Demo readiness (D)

Local lab only, synthetic data only. Goal: make the local instance ready to record a 3 to 5 minute product video. See `docs/demo-video-script.md`.

## Built

- `scripts/demo_scenario.py` and `python scripts/mg.py seed-demo-scenario [--keepalive]`. It refuses anything but the development lab (`validate_lab` plus `DEMO_MODE`, loopback origin, unprivileged port), logs in as the seeded admin and analyst through the real API, and writes only what is missing, so a second run is a no-op and operator edits survive. No reset or delete exists.
- Steps: heartbeat (only when contact is not recent); reviewed NET fixtures `normal`, `new-peer`, `failures`, `volume` through the real forwarder, then the real worker; DNS workspace switch and sensor opt-in, one approved fictional suffix (a normal baseline revision that carries the current peers and services forward), reviewed DNS fixtures giving a DNS-001 alert in the unified list; identity switch and opt-in, one extra fictional device with a static mapping and one hardware binding, the reviewed identity fixture giving ID-001 and ID-002; a CMMS and a NAC import applied through the dry-run then apply path, leaving one pending binding suggestion; one manual investigation (linked DNS-001 alert, two notes, assignment, under review) by the analyst; a second tenant `demo-isolation-b` onboarded through the operator CLI plus a read-only check, signed in as that tenant, that it sees none of the first tenant's records and gets 404 for a first-tenant alert; an audit anchor when the MinIO lab answers, otherwise a clean skip.
- `scripts/demo_screenshots.mjs`: one screenshot per scene at 1440x900, reduced motion off, into the ignored `artifacts/demo/`.
- `docs/demo-video-script.md`: storyline with click paths, roles, talking points, voice-over, pre-recording checklist and honest-claims rules.

## Honest limits

- The baseline and binding APIs refuse back-dated starts. The DNS and identity fixtures therefore keep every reviewed field except `ts`, which is re-based and compressed (2 s steps) to just after the approval. Stable record keys get a `-demo1` suffix and the rebased times derive from the approval time, so replays are duplicates, not conflicts. The NET fixtures keep their reviewed times.
- NET-004 needs a byte limit effective at the fixtures' November source times; the API forbids that, so the volume fixture adds events but no volume alert.
- The dev database still holds leftovers from earlier QA runs (a revoked QA sensor shown as a stale contact, QA investigations, one QA baseline revision on DEV-PM-01). They are not removed; the DNS approval carries that revision's peers forward. A clean take needs a fresh volume of this worktree's own compose project (steps in the script), which was not done here.
- Audit anchors go "behind" after any sign-in; the checklist re-anchors right before recording. The anchor store is the local MinIO lab, not independent custody.
- A sensor heartbeat counts as recent for 180 s; `--keepalive` keeps it alive while recording.
- MFA enrollment was not seeded (it would force a second step on a demo account); the key reference is configured so the Account security page works.

## Environment

Ignored `.env` gained `MFA_KEY_REF`, `AUDIT_ANCHOR_ENDPOINT` and the three `AUDIT_ANCHOR_*_REF` entries, all `file:` references to generated values under `data/generated/secrets/` (ignored). MinIO lab started as project `mgclaude-worm` on 127.0.0.1:19000 from `infra/compose/lab-worm.yaml` with generated credentials. API (8010), worker and web (3010) were restarted on the latest code; `doctor.py --services` reports ready at migration head `0054_audit_anchors`.

## Verification (actually run)

- `python scripts/mg.py seed-demo-scenario`: first run created everything and ended `complete`; second and third runs reported `unchanged` for every data step (only the audit anchor step may add an anchor because sign-ins grew the chain).
- `tests/test_demo_scenario.py`: 15 passed (lab refusals, no HTTP before refusal, clock-only rebasing, deterministic operation ids). `tests/integration/test_demo_scenario.py` against PostgreSQL 55441: 2 passed (first run creates DNS-001, ID-001, ID-002, one investigation, one suggestion; second run changes nothing; the other tenant's row counts stay zero in every owned table). `tests/test_local_tasks.py`: passed.
- `python scripts/mg.py lint`: ruff, ruff format, mypy (278 files), eslint and typecheck clean.
- Screenshots inspected: Overview, alerts, NET/DNS/ID evidence, investigation, audit and sensors pages show data with no empty or broken states.
- Not run: full suite, `pnpm build`, browser axe specs (no web changes).

## Reset checklist addendum (2026-11-25)

After a DB reset (volume of this worktree's own compose project only):

1. Migrate to head (`0052` now), `seed-demo`, then `seed-demo-scenario --keepalive` and leave it running while seeding and recording, so the sensor does not open SYS-001 heartbeat-gap alerts.
2. Move or clear the forwarder checkpoints in `data/generated/forwarder/`; stale checkpoints make the forwarder skip fixtures the new DB has never seen.
3. Use a fresh audit anchor bucket: set `AUDIT_ANCHOR_BUCKET` in the ignored `.env`, create it with `audit-anchor --init-bucket`, restart the API. The old WORM bucket holds a locked anchor from the wiped chain (`anchor_object_conflict`); do not delete the MinIO container, volume or bucket. The off-host backup bucket (`MEDIGUARD_BACKUP_BUCKET`) is separate and was not touched.
4. Anchor right before recording; each sign-in makes the anchor go "behind".
5. `DEMO_OUT_DIR` overrides the screenshot folder of `scripts/demo_screenshots.mjs`. The script also edits the first capture segment once (description) and captures its revision history (`17b`).

## Clean reset done (26 Nov 2026)

- Dev DB moved to 127.0.0.1:56440 (Windows reserves 55249-55648); `.env` updated, and 6212eaf widened the seed and operator dev-port allowlists.
- The `mgclaude` dev volume was wiped (`docker compose ... down -v`). The forwarder checkpoints moved to `data/generated/forwarder.pre-reset-202611261141`. A fresh anchor bucket was created with `audit-anchor --init-bucket`.
- `db-migrate` reached head 0056. `seed-demo` gave `created`; `audit-anchor` gave `anchored`. API 8010, worker-follow and web 3010 are on b8e6dd5+, and `doctor.py --services` reports ready.
- `seed-demo-scenario`: the first run created every step but ended `incomplete: no alert yet for SYS-001`, because a clean DB has no sensor-gap alert. After the real 180 s silence that followed, the second run with `--keepalive` sent a heartbeat and ended `complete: every expected alert family is present`. Keepalive is now running. The demo therefore shows one genuine SYS-001 that opened and then recovered; the three old QA rows are gone.
- AI stays disabled in the demo (`AI_ENABLED=false`); the assistance panel shows the deterministic explanation.
