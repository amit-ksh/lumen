# Checkpoint 192 - Review configuration retention dependencies

[MG-066](22-issue-backlog.md) | [FR-008/009/014/019 and NFR-011](02-requirements-and-acceptance.md) | [Retention ADR](adr/ADR-0045-source-retention-state.md) | [Protected upgrade rehearsal](191-combined-retention-upgrade-rehearsal.md)

An administrator can open a dependency review for an individual baseline or mapping revision from the existing device history. The review identifies the publication head, the revision's source-time selection window, retained event references, stored mapping candidates, truncated identity evidence and replay overlap. It requires a current administrator session and the exact tenant, parent, device, segment and revision. The read reports the observed dependencies. Separate policy and consent are required for removal.

Both production selectors first choose the highest version that has started. The earliest start among higher versions ends a lower version's selection window. State, effective expiry and device archive are evaluated after version selection, so a retired or expired version can still prevent its predecessor from affecting a historical observation. A higher version scheduled to start earlier can make a lower revision's window empty.

Ingestion resolves the reviewed input's original observation time. A fixture can register again at that time even if no corresponding source is registered today. The review shows time overlap independently for unexpired registrations in the same segment and for the pinned fixture catalogue. Overlap counts conservatively identify possible dependencies. Retained event and stored candidate facts remain visible after a source is fenced. A truncated identity event conservatively protects matching active revisions in its segment when their recorded address and declared validity interval could have matched. Later publication can shorten the current replay window while the review keeps older candidate evidence visible.

One PostgreSQL statement obtains the owned revision, current publication version, selection boundary and database references consistently. Composite foreign keys remain authoritative for recorded references. History with a missing published version or a numbering gap returns an unavailable result. The browser verifies the requested scope and shows retry for an unavailable or inconsistent response. The existing schema 0037 supports this read path.

## Verification

- The first API test reproduced the missing route. The earlier broad run passed 98 required PostgreSQL cases across configuration, baseline constraints, event snapshots, static identity and registration. The 101-candidate regression then reproduced a retained ambiguity whose omitted candidate had no stored reference. It also exposed the warning disappearing when a later publication shortened the current selection window. The review preserves that warning and excludes an unrelated address in the same segment.

- Seven final warning-strict PostgreSQL cases passed in 118.66 seconds. They cover both revision kinds, administrator and tenant boundaries, a missing history version, retired and fully shadowed schedules, a fixture that can still register, a fenced source with retained events, and the omitted 101st identity candidate through supersession. The browser wire test verified real inputs and responses for all 102 operations against the regenerated contract.
- The four final desktop and mobile cases passed. Administrators opened both revision reviews by keyboard, rejected an intentionally wrong parent identifier, retried against the real API and read the matching scope. Axe and viewport assertions passed. Viewers retained their normal inventory and history access.
- The initial strict type check exposed incompatible inferred SQL model types after choosing between baseline and mapping. The corrected typed query passed strict checking across 184 source files. Ruff lint and formatting passed for 372 files. Both offline API distributions match the two changed runtime modules and contain no private paths.
- All 360 client tests, web lint and formatting, and the pinned Next production build passed. The light reference was synchronized with 17 Hugeicons. The approved shared revision `73d00b4` returned HTTP 200 for the dashboard and API readiness.
- The staged scan covered 26 files, including 4,664 added lines in the five regenerated contract files. It found zero secrets and verified all 13 local links.

## Next checkpoint

Under MG-066, define the separately configured retention period and typed approval for a verified configuration scope. Keep publication continuity and source-time selection, preserve original evidence and audit proof, and verify retry and recovery before enabling physical removal. Inventory and source identities, audit lifecycle, MG-067/103 managed recovery and protected shared promotion remain open.
