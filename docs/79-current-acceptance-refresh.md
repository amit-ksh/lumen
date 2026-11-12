# Baseline capture readiness and current acceptance

Status: scoped UI correction and current acceptance verified after9098651. Preserve the full
[roadmap](28-implementation-roadmap.md), [state](implementation-state.md) and
[local startup](78-configured-local-startup.md). MG-002/060/061/093/099 and all
separate image/release/retained feature gates remain required.

## Planned increment

Inspect AGENTS, repository audit/roadmap/state, current manifests and migration
head, required CI selection, scripts/app_e2e.py and its typed browser fixtures,
Playwright configuration, capacity Dockerfile and actual spool/resource tests.
Verify Git work, running service identities and disposable/persistent DB mounts
before execution. The initial plan has no application behavior, schema, contract,
dependency, fixture, capture scope, provider enablement or active runtime pin
change. The observed loading defect below justifies the bounded UI correction.

Run the complete current functional backend gate with required PostgreSQL,
including native process and owned database crash/recovery cases. Then run the
complete real application browser suite and isolated required resource profile.
Keep throughput measurement free of competing heavy jobs. Preserve all existing
test cases, workload/latency bounds, privacy/auth/tenant checks and cleanup.
Collection or a prior partial result cannot replace these executions.

The existing disposable PostgreSQL container was stopped cleanly, with no OOM.
Its original ID, pinned image/configuration and tmpfs mount are inspected before
normal start. No recreate/reset command or developer DB operation is used.
The tmpfs test environment is disposable; no persistent test data is claimed
preserved across its earlier stop. The application remains on configured3001,
with its API/worker and persistent developer database separate from this lab.

Before/after tracked compiler/config/fixture hashes bind the functional gate.
External AI is disabled. Log/proof/JUnit outputs remain ignored artifacts and
must not disclose credentials or raw packet input. Poll the actual running
handle; a timeout in observation is not permission to restart work.

## Actual results

Backend driver39616 is terminal0: pytest --require-postgres -m "not capacity"
passes1182 cases, with4 required resource cases deselected, in4180.81s. JUnit
independently records1182 tests and zero failures/errors/skips. Driver wall time
is4205.09s; before/after tracked source hashes remain unchanged. No failures or
skips are hidden by the separate resource selection. Existing native CLI/API/
worker and all four owned PostgreSQL crash/interruption cases execute within
this full gate; their scoped earlier evidence is not substituted for the run.

Full browser72633 is terminal1:169 pass and three mobile baseline cases time out;
owned resources clean up and its before/after source hashes agree. Retain
checkpoint79-browser.log/proof.json. Original error snapshots are inspected
before normal Playwright output cleanup; they are not claimed as retained files.
All failures
reach capture-choice pagination: the select remains enabled with a placeholder
while the new page is fetching, and the observer can advance past the desired
page before its options render. Other choice panels already expose pending
state. This is an actual loading/interaction defect, not a passing browser gate.

Add a deterministic real-API regression holding initial and next-page responses,
requiring unavailable choices during fetch and preserved selected scope. Fix
BaselinePanel at its shared inventory/Baselines callers with an explicit busy,
disabled choice and loading announcement, retaining the selected PolicyContext.
Have the baseline journey wait for enabled, changed options after navigation;
do not add sleeps, automatic retries or larger timeouts. Run both red/green
regressions, original baseline cases, full browser and affected static/build
checks, then the isolated resource stage. Backend Python behavior is unchanged;
its complete execution remains separate from the initially failed UI gate.

Red56277 fails both projects on the actual enabled select while its real response
is held. After the shared UI correction, green36269 passes both in15.3s; driver
wall40.80s. No timeout, retry, workload or assertion is weakened. Web lint/types,
246 client tests, changed-file format and61-operation API/browser drift pass.
Final screenshot-enabled test source also passes its explicit type check.
Build88534 exits0 in25.71s. Verify the saved launcher2360, its descendant listener
19656 and exclusion of API17920 before stopping only that tree; taskkill exits0.
Restore hidden web launcher23256 on3001 after building. API/worker/DB are not
stopped, migrated or seeded. Final full browser37177 is running against current
source with independent log/proof and retained desktop/mobile loading/ready
screenshots. This run finishes terminal1:34 pass/140 fail after the new test's
capture fixture writes exhaust the shared setup administrator's unchanged
30-per-minute mutation budget. Worker restarts then hit the existing credential
login budget, producing cascading429s. Preserve this failed log/proof and its
first rate-budget context. No application rate-limit defect or exemption is
inferred: the new setup incorrectly shares an actor with unrelated cases.

Move only those fixture creations to the test case's own signed-in administrator,
using its ordinary cookie/CSRF API calls. Limits, clocks, retries, timeouts and
server behavior remain unchanged. Corrected test format/types pass; current full
174-case browser driver82147 is live with checkpoint79-browser-corrected.log/
proof.json. Wait for its terminal result and cleanup before isolated resources.

The user also requested a one-time continuation in this chat four hours later.
The app automation resume-mediguard-implementation fires at03:49 IST on
13 November2026 and resumes the full goal from actual files/jobs. Inspect the
same backend handle and its terminal proof, rather than restarting its already
successful execution. Delete the fulfilled one-time automation through the app;
the active implementation goal continues. No recurring reminder is left behind.

Independent standard dependency audits are terminal: locked uv export exits0,
pip-audit with required hashes exits0 and pnpm audit at HIGH exits0; both report
no known vulnerabilities in the application dependencies. These are not the
separate Zeek image assessment. Client test command exits0 in9.25s:246 passed,
zero failures/cancellations/skips. Its output-summary driver then fails Windows
CP1252 while printing a checkmark; saved test exit/proof and raw complete counters
are separately verified. Preserve that observer failure without rerunning or
misreporting the successful tests. Future Python summaries use ASCII/UTF-8.

## Final browser and isolated resource results

Corrected browser82147 is terminal0:174 passed in9.5m, no retries or skips,
source hashes unchanged and owned API/schema/web cleanup confirmed. Driver wall
time595.70s. Desktop1440 and mobile390 loading/ready screenshots are retained in
artifacts/checkpoint79-capture-{loading,loaded}-{desktop,mobile}.png and viewed.
Light surfaces, outline Hugeicons, native disabled controls, visible loading and
preserved selected scope/policy remain clear; loaded choices restore ordinary
interaction. Resource execution starts only after this browser job finishes and
port3100 is released.

Resource37433 is terminal0:21 passed in133.79s, comprising17 catalogue, two
unchanged1000-record performance cases and two actual bounded-tmpfs ENOSPC/CLI
recovery cases. Image2630703c29a92316a0d6b831d6cadc195e0aabd039ee8a8ec9bb7dabf5a5f0f9,
proof/log prefix checkpoint79-resource-9a47b2d8a6644591a983d1c94ae1daac. Five
source hashes are checked inside the pinned nonroot/read-only/capability-free
runner and unchanged afterwards; the labelled owned container is removed. No
competing heavy build/test/scan runs during throughput measurement. The private
4MiB spool and512MiB temporary mounts, exact CMD, original workload/targets,
replay/completion/audit and exact disk-full recovery checks are unchanged.

| Run | Pipeline records/s | Post-commit p50 | p95 | Maximum bound |
|---|---:|---:|---:|---:|
| 1 | 23.699 | 2.194s | 3.032s | 3.313s |
| 2 | 21.724 | 2.267s | 3.290s | 3.496s |

Both runs meet the original>=20 records/s and<=5s conservative maximum bound.
The finite ready Linux ASGI/four-worker profile has12 logical CPUs, Python3.13.18
and PostgreSQL18.6; it is hand-authored metadata with no Zeek version assigned.
It does not characterize native TCP/capture throughput, cold start, saturation
or a production SLA. Longer outages, DB-disk/quarantine/backoff/native/live,
image/source/embedded/build assessment, remote CI/fresh-machine/independent
release and every retained P1/P2 commitment remain. No schema/API/dependency/
fixture/capture/provider or active runtime pin changes; external AI remains off.
Next: MG-107/064/065 candidate publication/component/recipe assessment, MG-099
and the complete retained roadmap. The full application goal stays active.

Final handoff verifies338 local document links,569 generated inventory paths,
eight unchanged active runtime/profile/CI/fixture/lock files and three existing
Zeek patch hashes. Source scan passes563 text files with zero findings; all13
doctor/service checks pass. Current raw bytes match309 backend,389 browser and
five resource execution-source hashes. Normalize Markdown line endings under
the existing Git attributes; never reinterpret this as changing execution
source bytes. Credentials/private generated bundles remain ignored. The final
changed-file scan and staged review accompany the checkpoint commit. Separate
checkpoint80 source-candidate artifacts remain ignored pending their own review
publication; they are not silently included in this UI/acceptance checkpoint.
