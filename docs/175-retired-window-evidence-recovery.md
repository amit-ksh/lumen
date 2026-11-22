# Checkpoint 175 - Recovery verifies retired failure-window evidence

[MG-066/067](22-issue-backlog.md) | [FR-012/018/019 and NFR-009/011](02-requirements-and-acceptance.md) | [ADR-0045](adr/ADR-0045-source-retention-state.md)

A retired network investigation can still depend on the original NET-003 evidence. The previous recovery check validated the positive evaluation and its anchor event. In the real PostgreSQL reproduction, removing one witness made the alert's failure-snapshot endpoint return 503 while the recovery verifier accepted the database.

Recovery and the investigative API now share the same tenant-bound snapshot and witness validation. Recovery walks all immutable snapshots for each retired case's NET-003 matches in bounded pages, checks the current anchor and requires its latest positive count to agree. Each snapshot still needs the original source, device, responder tuple, rule, event-time interval, eligible admissions, approved original policy and five distinct witnesses in their stored positions. The alert endpoint keeps its current authorized wire contract and page bounds.

Format 8 includes the exact ordered history in the retirement digest. It binds the anchor state, every original snapshot's count and clocks, and the approved event facts for the anchor and its ordered witnesses. UUIDs and IP addresses use canonical text and timestamps use UTC, so the same archive matches across database time zones. The portable record carries the digest rather than individual event facts. Older formats remain readable. Format 7 keeps its original digest calculation and now also refuses structurally invalid window evidence. Exact comparison of original window history requires format 8 or a trusted direct reference.

## Verification

- The initial focused PostgreSQL test failed as expected because recovery accepted a missing witness. Four final focused cases passed in 28.58 seconds. They cover a missing match admission, a missing witness, a one-microsecond change to an otherwise valid witness, and loss of an earlier count-five snapshot while its count-six successor is still readable. The latter two cases preserve the original format 7 comparison while format 8 and direct comparison reject the changed evidence.
- A consistent logical PostgreSQL archive from an exported snapshot restored into a fresh owned database. The 349,912-byte archive verified from a different session time zone. Both direct and portable checks rejected loss of an earlier snapshot after restore. The in-memory rehearsal passed in 9.17 seconds. A second 349,903-byte rehearsal passed in 10.22 seconds and accepted a format 7 digest computed by the actual checkpoint174 verifier. Both owned databases were removed.
- Ruff lint and formatting for 347 files and strict typing for 177 sources passed. The OpenAPI document and all 96 browser operations match under pinned Node 24.22.2. The offline API wheel and source distribution both contain all four changed implementation modules byte for byte, with zero private archive paths.
- Both actual desktop and mobile viewer cases passed in 48.9 seconds. They rendered each NET-003 window with five witnesses through the normal route and checked the approved viewer projection. The lab admitted 11 reviewed records, replayed 11 duplicates and cleaned its owned resources. The final affected suite passed all 193 cases in 586.72 seconds. It covers original evidence reads, retirement and earlier retention classes, NET-004 recovery, canonical portable records and the recovery CLI.

- A third 349,900-byte restore passed in 10.02 seconds. Its PostgreSQL catalogue matched all 33 modeled foreign keys touching the eight positive-evidence tables. They include automatic and manual alert memberships, investigation handles, task and event receipts, admissions and identity candidates. Existing references use restrictive delete behavior. The final staged scan found no secrets across 20 paths and resolved 16 new local links.

## Next work

Use this verified evidence contract when designing the typed MG-066 positive-evidence expiry boundary for overlapping automatic and manual investigations. Retirement keeps the existing source pins. Positive-evidence erasure, audit lifecycle, managed backups and production release assessment remain open.
