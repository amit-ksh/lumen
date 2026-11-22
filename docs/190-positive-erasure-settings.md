# Checkpoint 190 - Administrator positive-evidence removal

[MG-066](22-issue-backlog.md) | [FR-012/014/018/019 and NFR-009/011](02-requirements-and-acceptance.md) | [ADR-0045](adr/ADR-0045-source-retention-state.md) | [Checkpoint189](189-positive-erasure-worker.md)

An administrator opens an existing expiry receipt and reviews the separate removal plan. Settings lists the exact authorized phase counts before requesting permanent removal. The request carries the plan digest, a fresh operation ID and explicit confirmation. A policy change or an expiry approval leaves removal awaiting separate consent. Role, tenant, CSRF and audit checks apply at the API boundary.

The same expiry shows the recorded operation reference and verified work while it waits, runs or completes. Each status read verifies the authorization, current journal and surviving evidence before reporting exact counts. The browser checks tenant and expiry ownership and verifies the returned consent receipt against the submitted intent. After a lost response it reads the current record on request. Reload uses the durable expiry link and does not submit the consent again. Source replay stays closed and the audit history remains available.

## Verification

- The initial isolated API test reproduced the missing review and consent routes. All nine final warning-strict PostgreSQL cases passed in 104.05 seconds. They cover viewer and analyst refusal, foreign scope, required CSRF, strict consent, stale-plan refusal, active and completed journal readback, exact retry, competing consent, guarded migration and real JSON validation for all 101 browser operations. The existing generated validator accepts the closed review and progress response union.
- The desktop and mobile browser journeys passed on separate owned schemas. The browser correctly required the consent checkbox, focused the dialog heading, recovered both the original expiry and the separate removal authorization after deliberately dropped responses, and displayed the same operation after reload with exactly one removal POST. Axe and viewport checks passed. Both owned browser environments were cleaned.
- Python lint and formatting passed for 370 files and strict typing passed for 183 sources. All 360 client tests, web lint and formatting, TypeScript and the pinned Next production build passed. Both offline API distributions included exact copies of the changed service and router with zero private paths. The synced light reference matched the tracked HTML and resolved all 17 local Hugeicons.

- The staged scan covered all 24 paths, including every added line of the five regenerated contract files, and reported zero secret findings. All 27 new local links resolved.
- The approved shared developer services had been stopped. They restarted at revision `73d00b4` on schema 0030. Both HTTP probes returned 200, all 13 doctor checks passed, and the worker reported zero outstanding or failed work. There was no shared migration, reseed or configuration change.

## Pending rollout

Rehearse the combined schema 0030-to-0037 upgrade and rollback on an owned restored clone under MG-066. Use the exact verified revision and preserve older receipts, role boundaries, rate budgets and replay fences. Actual shared promotion requires authorization for that revision. Configuration, identity and audit lifecycles, MG-067/103 managed recovery, MG-098 promotion and broader release acceptance remain open.
