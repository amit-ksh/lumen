# Checkpoint 170 - Connection-volume forwarder acceptance

[MG-098](22-issue-backlog.md) · [ADR-0009](adr/ADR-0009-ingestion-and-evaluation-correctness.md) · [ADR-0046](adr/ADR-0046-approved-connection-volume.md)

## Increment

Use the existing real TCP API and durable worker fixture, ordinary Forwarder and actual CLI subprocess recovery path. Extend their reviewed scenario table with all seven `metadata-v1-volume` records under the original approved 500-byte limit. Preserve the legacy three-task source contract; only the six originally configured observations receive NET-004 tasks, making 27 event evaluations and two volume matches.

The acceptance path must prove source completion, checkpoint restart, private spool ownership, an interrupted post-commit acknowledgement, competing-process exclusion, original batch recovery, wrong-origin refusal and changed-UID rotation without duplicate events or consequences. Snapshot comparisons now include exact directional counters and the original baseline revision as well as event fingerprints. The TCP analyst evidence must return the original exact counter/limit pairs; CLI recovery must retain both maximum signed 64-bit counters in PostgreSQL.

No runtime code, migration, dependency, shared service, payload parser or provider setting changes are planned. All test input remains reviewed synthetic connection metadata.

## Verification

All 64 existing forwarder unit and reviewed fixture-catalog cases passed in 56.21 seconds. Ruff check/format and staged whitespace checks passed for the modified test module.

The first TCP/CLI attempt produced nine fixture-setup connection timeouts in 33.22 seconds before any scenario ran. The existing isolated PostgreSQL container had stopped. Docker Desktop was running; the shared developer database remained healthy. Starting only `db-test` with the pinned Compose configuration restored loopback 55432 health without changing shared services, volumes or credentials. The rerun passed all nine cases in 760.75 seconds, with the two unchanged combined quarantine/human-gap cases deselected. The six ordinary TCP scenarios and three real CLI crash/recovery scenarios include the new volume input and preserve normal/NET-001/002/003 behavior. The native fixture verifies that its owned API, worker and CLI processes stop during cleanup. The isolated PostgreSQL service remains healthy for subsequent acceptance.

The volume path admits all seven records, completes the source, stores exactly 27 event evaluations and two NET-004 matches, and returns the original `(200, 301, 500)` and `(9223372036854775807, 9223372036854775807, 500)` byte facts to an analyst. Counter values, original baseline references, fingerprints, event/evaluation/match/alert/incident identities and source-completion identity survive ordinary restart and fresh-UID rotation. The CLI additionally proves exact original batch recovery after commit with its acknowledgement withheld, competing-process refusal, wrong-origin refusal and token-free output. No extra batch or detection consequence is created.

Actual commands were `pytest -q --require-postgres --tb=short tests/integration/test_forwarder_tcp.py -k "reviewed_forwarder_tcp_worker_restart or cli_process_crash_after_commit" --maxfail=1`, `pytest -q apps/forwarder/tests packages/contracts/tests/test_fixture_catalog.py --tb=short`, Ruff check/format and the whitespace gate. Commands used the existing pinned virtual environment and approved MediGuard loopback test credentials. Durable aggregate output is in ignored `artifacts/checkpoint170-tcp.log`. The complete-path staged secret scan found zero findings across nine changed paths and verified all ten added local Markdown links.

No production source, browser contract, dependency or schema changed. The web production build is unchanged from checkpoint169 and was not repeated. Linux disk-full/capacity, native Zeek, dependency/image audits, physical recovery and the combined upgrade remain separate gates.

## Next

MG-098 exact physical recovery and the combined schema 0030-to-0032 upgrade/rollback rehearsal precede protected developer promotion. MG-075 provider review, passive identity approval, later MG-066 lifecycles, MG-067/103 managed recovery and the wider release gates remain open.
